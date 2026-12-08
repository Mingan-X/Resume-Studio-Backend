#!/usr/bin/env python3
"""Activate an already staged, verified release; preserve application data and secrets."""
import argparse
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path('/opt/resume-studio')
SERVICES = ['ownership-reader', 'api', 'analysis-worker', 'index-worker', 'publisher',
            'infrastructure-publisher', 'analysis-reconciler', 'index-reconciler', 'lifecycle', 'proxy']

def command(args):
    subprocess.run(args, check=True)

def validate(release):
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

def health():
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        try:
            with urllib.request.urlopen('http://127.0.0.1:3000/ready',timeout=5) as response:
                if response.status==200:return
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError('API readiness failed')

def start(release):
    validate(release)
    infrastructure=['docker','compose','--env-file','/etc/resume-studio/infra.env','-f',
                    str(ROOT/'releases'/release['backend']/'infra/compose.yaml')]
    command(infrastructure+['up','-d','--wait','--wait-timeout','180','postgres','rabbitmq','qdrant'])
    configure(release)
    command(compose(release)+['up','-d',*SERVICES])
    health()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['start','activate','rollback'])
    parser.add_argument('--candidate',type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    current=ROOT/'release.json'
    if args.action=='start':
        start(json.loads(current.read_text()));return
    path=args.candidate if args.action=='activate' else ROOT/'previous-release.json'
    if path is None:raise ValueError('Explicit candidate required')
    release=json.loads(path.read_text())
    old=json.loads(current.read_text()) if current.exists() else None
    validate(release)
    try:
        start(release)
    except Exception:
        if old:start(old)
        raise
    if old:atomic(ROOT/'previous-release.json',json.dumps(old,indent=2))
    atomic(current,json.dumps({key:release[key] for key in ['backend','frontend','image']},indent=2))
    print('Release active; business data and migrations preserved')

if __name__=='__main__':
    main()
