#!/usr/bin/env python3
"""Read deployment dependencies without exposing credentials or media identifiers."""
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'server-migration'))
from start_handoff import remote

os.environ.setdefault('KUBECONFIG', str(Path.home() / 'kubeconfig'))
for resource in ('nodes', 'deployments,services,pvc -A', 'gitrepositories,kustomizations -n flux-system'):
    subprocess.run(['kubectl', '--request-timeout=10s', 'get', *resource.split()], check=False)
print(json.dumps(remote('pumped-piglet', r'''
import configparser,json,subprocess
from pathlib import Path
c=configparser.ConfigParser();c.read('/etc/photo-enrichment/pg_service.conf')
print(json.dumps({'database':{k:v for k,v in c['photo_pipeline'].items() if k in ('host','port','dbname','user','sslmode')},
 'service':subprocess.check_output(['systemctl','is-active','video-summary.socket'],text=True).strip(),
 'backfill':subprocess.check_output(['systemctl','show','video-backfill-health.service','-p','ExecStart','--value'],text=True).strip()}))
''', {})))
