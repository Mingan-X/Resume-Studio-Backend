#!/usr/bin/env python3
"""Send a release through the component's forced SSH command; never print secrets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile


def bundle(output, directory=Path('dist')):
    if not (directory / 'index.html').is_file():
        raise ValueError('Build dist before publishing')
    with tarfile.open(output, 'w', format=tarfile.PAX_FORMAT) as archive:
        for path in sorted(directory.rglob('*')):
            if path.is_symlink():
                raise ValueError('Symlinks are not release assets')
            if path.is_file():
                info = tarfile.TarInfo('dist/' + path.relative_to(directory).as_posix())
                info.size = path.stat().st_size
                info.mode = 0o644
                with path.open('rb') as source:
                    archive.addfile(info, source)


def deploy(component, archive_path):
    sha = os.environ['GITHUB_SHA']
    host = os.environ['DEPLOY_SSH_HOST']
    user = os.environ['DEPLOY_SSH_USER']
    if not re.fullmatch(r'[a-f0-9]{40}', sha):
        raise ValueError('Full commit SHA required')
    if not re.fullmatch(r'[a-zA-Z0-9.-]+', host) or not re.fullmatch(r'[a-z_][a-z0-9_-]*', user):
        raise ValueError('Invalid deployment endpoint')
    payload = archive_path.read_bytes() if archive_path else b''
    header = {'sha': sha, 'archiveSha256': hashlib.sha256(payload).hexdigest()}
    if component == 'backend':
        header.update(image=os.environ['RELEASE_IMAGE'], registryToken=os.environ['REGISTRY_TOKEN'],
                      registryUsername=os.environ['REGISTRY_USERNAME'])
    elif not payload:
        raise ValueError('Frontend artifact required')
    with tempfile.TemporaryDirectory(prefix='resume-studio-ssh-') as temporary:
        root = Path(temporary)
        key = root / 'key'
        known = root / 'known_hosts'
        key.write_text(os.environ['DEPLOY_SSH_KEY'].rstrip() + '\n')
        known.write_text(os.environ['DEPLOY_SSH_KNOWN_HOSTS'].rstrip() + '\n')
        key.chmod(0o600)
        known.chmod(0o600)
        command = ['ssh', '-F', '/dev/null', '-i', str(key), '-o', 'BatchMode=yes',
                   '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
                   '-o', 'UserKnownHostsFile=' + str(known), '-o', 'ConnectTimeout=15',
                   '-o', 'ServerAliveInterval=20', '-o', 'ServerAliveCountMax=3',
                   user + '@' + host, 'deploy']
        subprocess.run(command, input=json.dumps(header).encode() + b'\n' + payload,
                       check=True, timeout=1080)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='action', required=True)
    package = commands.add_parser('bundle')
    package.add_argument('--output', type=Path, required=True)
    publish = commands.add_parser('deploy')
    publish.add_argument('component', choices=['backend', 'frontend'])
    publish.add_argument('--bundle', type=Path)
    args = parser.parse_args()
    if args.action == 'bundle':
        bundle(args.output)
    else:
        deploy(args.component, args.bundle)
