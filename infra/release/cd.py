#!/usr/bin/env python3
"""Root-owned forced command for one component; fetch source only from its stable branch."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone

ROOT = Path('/opt/resume-studio')
WEB = Path('/srv/resume-studio/releases')
MAX_BYTES = 64 * 1024 * 1024
COMPONENTS = {'backend': ('Resume-Studio-Backend', 'master'),
              'frontend': ('Resume-Studio-Frontend', 'main')}


def run(args, **kwargs):
    return subprocess.run(args, check=True, timeout=240, **kwargs)


def request(stream, component, payload):
    line = stream.readline(16385)
    if len(line) > 16384 or not line.endswith(b'\n'):
        raise ValueError('Invalid release header')
    header = json.loads(line)
    fields = {'sha', 'archiveSha256'}
    if component == 'backend':
        fields |= {'image', 'registryToken', 'registryUsername'}
    if not isinstance(header, dict) or set(header) != fields or not all(isinstance(v, str) for v in header.values()):
        raise ValueError('Invalid release fields')
    if not re.fullmatch(r'[a-f0-9]{40}', header['sha']) or not re.fullmatch(r'[a-f0-9]{64}', header['archiveSha256']):
        raise ValueError('Invalid release identity')
    if component == 'backend':
        if not re.fullmatch(r'ghcr.io/mingan-x/resume-studio-backend@sha256:[a-f0-9]{64}', header['image']):
            raise ValueError('Immutable project image required')
        if not re.fullmatch(r'[A-Za-z0-9_\[\]-]{1,100}', header['registryUsername']) or not re.fullmatch(r'[^\s]{1,10000}', header['registryToken']):
            raise ValueError('Invalid ephemeral registry authorization')
    digest = hashlib.sha256()
    size = 0
    with payload.open('wb') as output:
        while chunk := stream.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_BYTES:
                raise ValueError('Release artifact too large')
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest() != header['archiveSha256'] or (component == 'backend' and size) or (component == 'frontend' and not size):
        raise ValueError('Release artifact checksum or size mismatch')
    return header


def extract(archive_path, destination, required_prefix=None):
    total = 0
    seen = set()
    with tarfile.open(archive_path, 'r:') as archive:
        for member in archive:
            name = PurePosixPath(member.name)
            if name.is_absolute() or '..' in name.parts or '\\' in member.name or not name.parts:
                raise ValueError('Unsafe archive path')
            if required_prefix and name.parts[0] != required_prefix:
                raise ValueError('Unexpected artifact root')
            if not (member.isdir() or member.isfile()) or name.as_posix() in seen:
                raise ValueError('Archive links, special files and duplicate entries are forbidden')
            seen.add(name.as_posix())
            total += member.size
            if len(seen) > 10000 or total > MAX_BYTES:
                raise ValueError('Expanded release artifact too large')
            target = destination.joinpath(*name.parts)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                target.chmod(0o755)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                parent = target.parent
                while parent != destination:
                    parent.chmod(0o755)
                    parent = parent.parent
                with archive.extractfile(member) as source, target.open('xb') as output:
                    shutil.copyfileobj(source, output)
                target.chmod(0o755 if member.mode & 0o111 else 0o644)


def stage_source(component, sha, temporary):
    repo, branch = COMPONENTS[component]
    cache = ROOT/'cd-cache'/component
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        run(['git', 'init', '--bare', str(cache)], stdout=subprocess.DEVNULL)
    run(['git', '-C', str(cache), 'fetch', '--depth=1',
         'https://github.com/Mingan-X/' + repo + '.git', 'refs/heads/' + branch], stdout=subprocess.DEVNULL)
    actual = subprocess.check_output(['git', '-C', str(cache), 'rev-parse', 'FETCH_HEAD'], text=True).strip()
    if actual != sha:
        raise ValueError('Requested build is not the current stable branch; refusing stale release')
    destination = ROOT/'releases'/sha
    identity = {'component': component, 'commit': sha}
    if destination.exists():
        marker = destination/'.cd-source.json'
        if not marker.is_file() or json.loads(marker.read_text()) != identity:
            raise ValueError('Existing release directory has no matching source identity')
        return destination
    archive = temporary/'source.tar'
    run(['git', '-C', str(cache), 'archive', '--format=tar', '--output=' + str(archive), sha])
    with tempfile.TemporaryDirectory(prefix='.cd-source-', dir=ROOT/'releases') as working:
        staging = Path(working)/'source'
        staging.mkdir(mode=0o755)
        staging.chmod(0o755)
        extract(archive, staging)
        (staging/'.cd-source.json').write_text(json.dumps(identity))
        staging.rename(destination)
    return destination


def migrations(directory):
    root = directory/'prisma/migrations'
    if not root.is_dir():
        raise ValueError('Migration manifest is missing')
    # The initial release was staged from Windows. Compare Git-equivalent line
    # endings only; never rewrite migration files or execute them in this path.
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def guard_migrations(old, new):
    if migrations(old) != migrations(new):
        raise ValueError('Database migrations changed; use the reviewed migration release procedure first')


def stage_frontend(sha, payload, checksum):
    destination = WEB/sha
    if destination.exists():
        marker = destination/'.cd-artifact-sha256'
        if not marker.is_file() or marker.read_text() != checksum:
            raise ValueError('Refusing to replace a different immutable frontend artifact')
        return
    with tempfile.TemporaryDirectory(prefix='.cd-frontend-', dir=WEB) as working:
        staging = Path(working)/'release'
        staging.mkdir(mode=0o755)
        staging.chmod(0o755)
        extract(payload, staging, required_prefix='dist')
        if not (staging/'dist/index.html').is_file():
            raise ValueError('Frontend index is missing')
        (staging/'.cd-artifact-sha256').write_text(checksum)
        staging.rename(destination)


def pull_image(header, temporary):
    config = temporary/'registry'
    config.mkdir(mode=0o700)
    base = ['docker', '--config', str(config)]
    run(base + ['login', 'ghcr.io', '-u', header['registryUsername'], '--password-stdin'],
        input=header.pop('registryToken') + '\n', text=True, stdout=subprocess.DEVNULL)
    try:
        run(base + ['pull', header['image']])
    finally:
        subprocess.run(base + ['logout', 'ghcr.io'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)


def manager():
    spec = importlib.util.spec_from_file_location('resume_release_manager', ROOT/'manage.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def deploy(component, stream):
    os.umask(0o077)
    release_manager = manager()
    with tempfile.TemporaryDirectory(prefix='resume-studio-cd-') as working:
        temporary = Path(working)
        payload = temporary/'artifact.tar'
        header = request(stream, component, payload)
        with release_manager.release_lock():
            current = json.loads((ROOT/'release.json').read_text())
            source = stage_source(component, header['sha'], temporary)
            candidate = dict(current)
            candidate[component] = header['sha']
            if component == 'backend':
                guard_migrations(ROOT/'releases'/current['backend'], source)
                release_manager.atomic(ROOT/'staged-backend.json',json.dumps({'backend':header['sha'],'image':header['image']}))
                pull_image(header, temporary)
                candidate['image'] = header['image']
            else:
                stage_frontend(header['sha'], payload, header['archiveSha256'])
            release_manager.activate(candidate)
            evidence = ROOT/'evidence/cd'
            evidence.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            (evidence/(timestamp + '-' + component + '-' + header['sha'] + '.json')).write_text(
                json.dumps({'component': component, 'previous': current, 'release': candidate,
                            'health': 'passed', 'databaseMigrations': 'unchanged'}, indent=2))
            print(json.dumps({'status': 'deployed', 'component': component, 'release': candidate}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('component', choices=COMPONENTS)
    args = parser.parse_args()
    try:
        deploy(args.component, sys.stdin.buffer)
    except Exception as error:
        # Header/credential contents and subprocess input must never enter logs.
        reason = str(error) if isinstance(error, ValueError) else type(error).__name__
        print('Deployment failed: ' + reason, file=sys.stderr)
        raise SystemExit(1)
