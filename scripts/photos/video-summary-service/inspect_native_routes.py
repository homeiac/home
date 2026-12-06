#!/usr/bin/env python3
"""Read service selectors for narrowly scoped native-search egress rules."""
import json,os
from pathlib import Path
from provision_k8s import KUB,run
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
for name in ('immich-server','photo-bonsai'):
    service=json.loads(run(KUB+['get','svc',name,'-n','immich-pilot','-o','json']))
    print(json.dumps({'service':name,'selector':service['spec']['selector'],'ports':service['spec']['ports']}))
