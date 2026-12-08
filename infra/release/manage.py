#!/usr/bin/env python3
"""Activate an already staged, verified release; preserve application data and secrets."""
import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from uuid import uuid4

ROOT = Path('/opt/resume-studio')
SERVICES = ['ownership-reader', 'api', 'analysis-worker', 'index-worker', 'publisher',
            'infrastructure-publisher', 'analysis-reconciler', 'index-reconciler', 'lifecycle', 'proxy']

def command(args):
    subprocess.run(args, check=True, timeout=240)

@contextmanager
def release_lock():
    import fcntl
    with (ROOT/'deploy.lock').open('a') as lock:
        deadline=time.monotonic()+600
        while True:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic()>=deadline:
                    raise TimeoutError('Another release still owns the deployment lock')
                time.sleep(1)
        try:
            yield
        finally:
            fcntl.flock(lock,fcntl.LOCK_UN)

def validate(release):
    if set(release) != {'backend','frontend','image'}:
        raise ValueError('Invalid release fields')
    for field in ['backend', 'frontend']:
        if not re.fullmatch(r'[a-f0-9]{40}', release[field]):
            raise ValueError('Invalid commit')
    if not re.fullmatch(r'ghcr.io/mingan-x/resume-studio-backend@sha256:[a-f0-9]{64}', release['image']):
        raise ValueError('Immutable image required')
    info = json.loads(subprocess.check_output(['docker', 'image', 'inspect', release['image']], text=True))[0]
    if info['Config']['Labels'].get('org.opencontainers.image.revision') != release['backend']:
        raise ValueError('Image commit mismatch')
    if not (ROOT/'releases'/release['backend']/'infra/release/compose.yaml').is_file():
        raise ValueError('Backend has not been staged')
    if not (Path('/srv/resume-studio/releases')/release['frontend']/'dist/index.html').is_file():
        raise ValueError('Frontend has not been staged')

def compose(release):
    return ['docker', 'compose', '--env-file', str(ROOT/'release.env'),
            '-f', str(ROOT/'releases'/release['backend']/'infra/release/compose.yaml'),
            '-f', str(ROOT/'releases'/release['frontend']/'deploy/compose.frontend.yaml'),
            '-f', str(ROOT/'releases'/release['frontend']/'deploy/compose.behind-panel.yaml')]

def atomic(path, content):
    temporary=path.with_suffix(path.suffix+'.new')
    temporary.write_text(content)
    os.chmod(temporary,0o600)
    temporary.replace(path)

def configure(release):
    values=dict(line.split('=',1) for line in (ROOT/'release.env').read_text().splitlines() if '=' in line)
    values.update(APP_IMAGE=release['image'], FRONTEND_DIST=f"/srv/resume-studio/releases/{release['frontend']}/dist",
                  FRONTEND_CONFIG_DIR=f"/opt/resume-studio/releases/{release['frontend']}/deploy")
    atomic(ROOT/'release.env',''.join(key+'='+value+'\n' for key,value in values.items()))
    command(compose(release)+['config','--quiet'])

def health(release):
    expected=hashlib.sha256((Path('/srv/resume-studio/releases')/release['frontend']/'dist/index.html').read_bytes()).digest()
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        try:
            with urllib.request.urlopen('http://127.0.0.1:3000/ready',timeout=5) as response:
                if response.status!=200:raise RuntimeError('API not ready')
            for endpoint in ['http://127.0.0.1:18082/', 'https://resume.minganx.top/']:
                request=urllib.request.Request(endpoint,headers={'Host':'resume.minganx.top'})
                with urllib.request.urlopen(request,timeout=8) as response:
                    if response.status!=200 or hashlib.sha256(response.read(2*1024*1024)).digest()!=expected:
                        raise RuntimeError('Frontend release does not match the requested artifact')
            with urllib.request.urlopen('https://resume.minganx.top/health',timeout=8) as response:
                if response.status!=200 or json.load(response).get('status')!='ok':
                    raise RuntimeError('Public API health failed')
            return
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError('API or frontend release health check failed')

def start(release):
    validate(release)
    infrastructure=['docker','compose','--env-file','/etc/resume-studio/infra.env','-f',
                    str(ROOT/'releases'/release['backend']/'infra/compose.yaml')]
    command(infrastructure+['up','-d','--wait','--wait-timeout','180','postgres','rabbitmq','qdrant'])
    configure(release)
    command(compose(release)+['up','-d',*SERVICES])
    health(release)

def cleanup_images():
    # Activation is already committed. Cleanup must not trigger a rollback.
    try:
        spec=importlib.util.spec_from_file_location('release_image_retention',ROOT/'image_retention.py')
        retention=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(retention)
        report=retention.prune(ROOT,apply=True)
        atomic(ROOT/'image-retention.json',json.dumps(report,indent=2))
        evidence=ROOT/'evidence/image-retention'
        evidence.mkdir(parents=True,exist_ok=True)
        atomic(evidence/(str(time.time_ns())+'-'+uuid4().hex+'.json'),json.dumps(report,indent=2))
        print(f"Image cleanup: {len(report['removed'])} removed; {len(report['failed'])} failed; {len(report['skipped'])} skipped")
        if report['failed']:
            print('::warning::Some old project images could not be removed; release remains active.')
    except Exception as error:
        print('::warning::Image cleanup skipped ('+type(error).__name__+'); release remains active.')

def activate(release):
    current=ROOT/'release.json'
    old=json.loads(current.read_text()) if current.exists() else None
    validate(release)
    if old==release:
        health(release)
        print('Requested release already active and healthy')
        cleanup_images()
        return
    try:
        start(release)
    except Exception:
        if old:start(old)
        raise
    if old:atomic(ROOT/'previous-release.json',json.dumps(old,indent=2))
    atomic(current,json.dumps(release,indent=2))
    print('Release active; business data and migrations preserved')
    cleanup_images()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['start','activate','rollback'])
    parser.add_argument('--candidate',type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    with release_lock():
        if args.action=='start':
            start(json.loads((ROOT/'release.json').read_text()));return
        path=args.candidate if args.action=='activate' else ROOT/'previous-release.json'
        if path is None:raise ValueError('Explicit candidate required')
        activate(json.loads(path.read_text()))

if __name__=='__main__':
    main()
