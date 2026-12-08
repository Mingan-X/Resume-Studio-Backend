#!/usr/bin/env python3
"""Release-scoped image retention. CLI is dry-run; caller holds deploy.lock."""
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import time

REPOSITORY = 'ghcr.io/mingan-x/resume-studio-backend'
MINIMUM_AGE = timedelta(hours=24)
MAX_REMOVALS = 20
SHA = re.compile(r'[a-f0-9]{40}')
IMAGE_ID = re.compile(r'sha256:[a-f0-9]{64}')
IMAGE_REF = re.compile(re.escape(REPOSITORY) + r'@sha256:[a-f0-9]{64}')


class RetentionError(Exception):
    pass


def read_file(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise RetentionError('Missing or unsafe release metadata')
    return path.read_bytes()


def record(data, staged=False):
    value = json.loads(data)
    fields = {'backend', 'image'} if staged else {'backend', 'frontend', 'image'}
    if not isinstance(value, dict) or set(value) != fields or not all(isinstance(v, str) for v in value.values()):
        raise RetentionError('Invalid release record')
    if not SHA.fullmatch(value['backend']) or not IMAGE_REF.fullmatch(value['image']):
        raise RetentionError('Invalid protected image')
    if not staged and not SHA.fullmatch(value['frontend']):
        raise RetentionError('Invalid frontend identity')
    return value


def release_source(root, revision):
    if not isinstance(revision, str) or not SHA.fullmatch(revision):
        return False
    path = root/'releases'/revision/'infra/release/compose.yaml'
    try:
        if path.resolve(strict=True) != path.absolute():
            return False
        return re.search(rb'^name: resume-studio\s*$', read_file(path), re.MULTILINE) is not None
    except (OSError, RetentionError):
        return False


def metadata(root):
    raw = {name: read_file(root/name) for name in ['release.json', 'previous-release.json', 'release.env']}
    staged = root/'staged-backend.json'
    if staged.exists() or staged.is_symlink():
        raw['staged-backend.json'] = read_file(staged)
    records = [record(raw['release.json']), record(raw['previous-release.json'])]
    if 'staged-backend.json' in raw:
        records.append(record(raw['staged-backend.json'], staged=True))
    configured = [line.split('=', 1)[1] for line in raw['release.env'].decode().splitlines()
                  if line.startswith('APP_IMAGE=')]
    if configured != [records[0]['image']]:
        raise RetentionError('Running configuration disagrees with current release')
    if not all(release_source(root, r['backend']) for r in records):
        raise RetentionError('Protected release source is missing or not owned by this project')
    return raw, records


def docker_runner():
    deadline = time.monotonic() + 120
    def run(args):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RetentionError('Cleanup time budget exhausted')
        try:
            result = subprocess.run(['docker', *args], capture_output=True,
                                    timeout=min(20, remaining), check=False)
        except subprocess.TimeoutExpired as error:
            raise RetentionError('Docker cleanup operation timed out') from error
        if result.returncode:
            raise RetentionError('Docker cleanup operation failed')
        return result.stdout
    return run


def inspect_images(refs, runner):
    items = []
    refs = sorted(set(refs))
    for offset in range(0, len(refs), 64):
        batch = refs[offset:offset+64]
        values = json.loads(runner(['image', 'inspect', *batch]))
        if not isinstance(values, list) or len(values) != len(batch):
            raise RetentionError('Incomplete Docker image metadata')
        for value in values:
            if not isinstance(value, dict) or not IMAGE_ID.fullmatch(value.get('Id', '')):
                raise RetentionError('Invalid Docker image identity')
        items.extend(values)
    return items


def containers(runner):
    ids = runner(['ps', '-aq']).decode().split()
    if not ids:
        raise RetentionError('No running project found')
    values = json.loads(runner(['inspect', *ids]))
    if not isinstance(values, list) or len(values) != len(ids):
        raise RetentionError('Incomplete container metadata')
    for value in values:
        if not isinstance(value, dict) or not IMAGE_ID.fullmatch(value.get('Image', '')):
            raise RetentionError('Invalid container image identity')
    return values


def project_matches(root, current, identifier, values):
    backend_directory = root/'releases'/current['backend']/'infra/release'
    apis = [c for c in values if c.get('Config', {}).get('Labels', {}).get('com.docker.compose.project') == 'resume-studio'
            and c['Config']['Labels'].get('com.docker.compose.service') == 'api'
            and c.get('State', {}).get('Running') is True]
    if len(apis) != 1:
        raise RetentionError('Expected one running project API')
    api = apis[0]
    labels = api['Config']['Labels']
    if api['Image'] != identifier or api['State'].get('Health', {}).get('Status') != 'healthy' \
            or labels.get('org.opencontainers.image.revision') != current['backend'] \
            or str(backend_directory/'compose.yaml') not in labels.get('com.docker.compose.project.config_files', '').split(',') \
            or labels.get('com.docker.compose.project.working_dir') != str(backend_directory) \
            or labels.get('com.docker.compose.project.environment_file') != str(root/'release.env'):
        raise RetentionError('Project ownership or active release is inconsistent')


def repository(ref):
    if '@' in ref:
        return ref.split('@', 1)[0]
    return ref.rsplit(':', 1)[0] if ':' in ref.rsplit('/', 1)[-1] else ref


def eligible(image, protected, now, root):
    if image['Id'] in protected:
        return False
    refs = (image.get('RepoTags') or []) + (image.get('RepoDigests') or [])
    # Unknown/dangling images and IDs shared with another repository stay intact.
    if not refs or any(not isinstance(r, str) or repository(r) != REPOSITORY for r in refs):
        return False
    if not any(IMAGE_REF.fullmatch(r) for r in image.get('RepoDigests') or []):
        return False
    revision = image.get('Config', {}).get('Labels', {}).get('org.opencontainers.image.revision')
    if not release_source(root, revision):
        return False
    try:
        created = datetime.fromisoformat(image['Created'].replace('Z', '+00:00'))
        if created.tzinfo is None:
            raise ValueError('Missing timezone')
    except (KeyError, ValueError, TypeError) as error:
        raise RetentionError('Invalid image age') from error
    return now - created >= MINIMUM_AGE


def prune(root, *, runner=None, now=None, apply=False):
    """Caller must hold the same deploy.lock used for staging and activation."""
    root = Path(root)
    runner = runner or docker_runner()
    now = now or datetime.now(timezone.utc)
    raw, records = metadata(root)
    protected = set()
    current_id = None
    for index, release in enumerate(records):
        image = inspect_images([release['image']], runner)[0]
        if release['image'] not in (image.get('RepoDigests') or []) \
                or image.get('Config', {}).get('Labels', {}).get('org.opencontainers.image.revision') != release['backend']:
            raise RetentionError('Protected image revision mismatch')
        protected.add(image['Id'])
        if index == 0:
            current_id = image['Id']
    active = containers(runner)
    project_matches(root, records[0], current_id, active)
    protected.update(c['Image'] for c in active)  # Includes stopped and foreign containers.
    ids = runner(['image', 'ls', '--all', '--quiet', '--no-trunc']).decode().split()
    images = inspect_images(ids, runner)
    candidates = sorted({i['Id'] for i in images if eligible(i, protected, now, root)})
    report = {'checkedAt': now.isoformat(), 'apply': apply, 'minimumAgeHours': 24,
              'protected': sorted(protected), 'candidates': candidates,
              'removed': [], 'failed': [], 'skipped': []}
    if not apply:
        return report
    for identifier in candidates[:MAX_REMOVALS]:
        try:
            if metadata(root)[0] != raw:
                raise RetentionError('Release metadata changed during cleanup')
            project_matches(root, records[0], current_id, containers(runner))
            fresh = inspect_images([identifier], runner)[0]
            if not eligible(fresh, protected, now, root) \
                    or runner(['ps', '-aq', '--filter', 'ancestor=' + identifier]).strip():
                report['skipped'].append(identifier)
                continue
            runner(['image', 'rm', identifier])  # Never --force and never global prune.
            report['removed'].append(identifier)
        except (OSError, ValueError, RetentionError):
            report['failed'].append(identifier)
    return report


if __name__ == '__main__':
    root = Path('/opt/resume-studio')
    spec = importlib.util.spec_from_file_location('release_manager', root/'manage.py')
    manager = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(manager)
    with manager.release_lock():
        print(json.dumps(prune(root), indent=2))
