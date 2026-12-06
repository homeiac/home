#!/usr/bin/env python3
"""Report only permission labels for the two explicitly authorized bootstrap keys."""
import base64,json,os
from pathlib import Path
from provision_k8s import KUB,run
from probe_immich_search import request
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
for name in ('immich-family-viewers','immich-pet-tagger'):
    secret=json.loads(run(KUB+['get','secret',name,'-n','immich-pilot','-o','json']))
    key=base64.b64decode(secret['data']['api-key']).decode().strip()
    info=request(key,'/api-keys/me')
    print(json.dumps({'bootstrap_secret':name,'permissions':info['permissions']}))
