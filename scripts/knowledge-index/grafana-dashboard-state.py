#!/usr/bin/env python3
"""Read the dashboard Grafana serves using the sidecar's existing local credentials."""
import argparse
import json
import os
from pathlib import Path
import subprocess


def served_dashboard(uid: str = "knowledge-index") -> dict:
    """Keep credentials inside the pod; return only dashboard JSON over kubectl."""
    os.environ.setdefault('KUBECONFIG', str(Path.home()/'kubeconfig'))
    code='''import base64,json,os,sys,urllib.parse,urllib.request
credentials=(os.environ['REQ_USERNAME']+':'+os.environ['REQ_PASSWORD']).encode()
request=urllib.request.Request('http://localhost:3000/api/dashboards/uid/' + urllib.parse.quote(sys.argv[1], safe=''),
    headers={'Authorization':'Basic '+base64.b64encode(credentials).decode(),'X-Grafana-Org-Id':'1'})
with urllib.request.urlopen(request,timeout=20) as response:
    print(response.read().decode())
'''
    return json.loads(subprocess.check_output(['kubectl','-n','monitoring','exec','-i',
        'deployment/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard','--','python','-c',code,uid],text=True))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--uid', default='knowledge-index')
    parser.add_argument('--expected', type=Path, help='Check the exact panel definitions against a dashboard JSON file')
    args = parser.parse_args()
    value=served_dashboard(args.uid);dashboard=value['dashboard']
    if args.expected:
        expected = json.loads(args.expected.read_text())
        if not value['meta']['provisioned'] or any(dashboard[k] != expected[k] for k in ('uid', 'title', 'panels')):
            raise SystemExit('Provisioned dashboard differs from expected UID, title or panels')
    print(json.dumps(dict(uid=dashboard['uid'],version=dashboard.get('version'),meta=value['meta'],
        panels=len(dashboard['panels']),first_panels=[p['title'] for p in dashboard['panels'][:8]]),indent=2))
