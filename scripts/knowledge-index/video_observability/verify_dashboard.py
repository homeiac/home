#!/usr/bin/env python3
"""Independently compare served video panels and query their actual datasource.

Uses Grafana's existing sidecar credentials inside its pod. No credentials leave
that pod. Store only the resulting aggregate readback in a private receipt file.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

REMOTE = r'''
import base64,json,os,sys,time,urllib.parse,urllib.request
spec=json.load(sys.stdin)
header={'Authorization':'Basic '+base64.b64encode((os.environ['REQ_USERNAME']+':'+os.environ['REQ_PASSWORD']).encode()).decode(),'X-Grafana-Org-Id':'1'}
def get(path):
 with urllib.request.urlopen(urllib.request.Request('http://localhost:3000'+path,headers=header),timeout=25) as response:
  return json.load(response)
served=get('/api/dashboards/uid/'+urllib.parse.quote(spec['uid'],safe=''))
actual={p['id']:p for p in served['dashboard']['panels']}
results=[]
for expected in spec['panels']:
 panel=actual[expected['id']]
 if panel != expected:raise ValueError('Served panel differs from expected source: '+str(expected['id']))
 queries=[]
 for target in panel.get('targets',[]):
  expression=target['expr'].replace('$instance','.*')
  result=get('/api/datasources/proxy/uid/prometheus/api/v1/query?'+urllib.parse.urlencode({'query':expression}))
  if result.get('status')!='success':raise ValueError('Datasource query failed')
  query={'refId':target['refId'],'expression':expression,'data':result['data'],'warnings':result.get('warnings',[])}
  if 'time() - 90' in expression:
   evaluation=time.time()+120
   expired=get('/api/datasources/proxy/uid/prometheus/api/v1/query?'+urllib.parse.urlencode({'query':expression,'time':evaluation}))
   if expired.get('status')!='success' or expired['data']['result']:raise ValueError('Expired occupancy was not withheld')
   query['expiry_probe']={'kind':'fixed existing TSDB evaluated 120s later; not a future workload observation','evaluation_time':evaluation,'returned_series':0}
  queries.append(query)
 results.append({'id':panel['id'],'title':panel['title'],'queries':queries})
print(json.dumps({'observed_ns':time.time_ns(),'uid':spec['uid'],'dashboard_version':served['dashboard']['version'],'provisioned':served['meta']['provisioned'],'source_revision':spec['source_revision'],'panels_match':True,'panels':results}))
'''


def main() -> None:
    """Read a generated ConfigMap and retain source-bound aggregate live evidence."""
    import yaml
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected', type=Path, required=True)
    parser.add_argument('--source-revision', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    config = yaml.safe_load(args.expected.read_text())
    dashboard = json.loads(config['data']['knowledge-index.json'])
    start = next(i for i, p in enumerate(dashboard['panels']) if p['title'].startswith('Video processing · Cricket'))
    panels = [dashboard['panels'][start]]
    for panel in dashboard['panels'][start + 1:]:
        if panel['type'] == 'row':
            break
        panels.append(panel)
    spec = {'uid': dashboard['uid'], 'source_revision': args.source_revision, 'panels': panels}
    environment = dict(os.environ)
    environment.setdefault('KUBECONFIG', str(Path.home() / 'kubeconfig'))
    raw = subprocess.check_output(['kubectl', '-n', 'monitoring', 'exec', '-i',
        'deployment/kube-prometheus-stack-grafana', '-c', 'grafana-sc-dashboard',
        '--', 'python', '-c', REMOTE], input=json.dumps(spec), text=True,
        env=environment, timeout=180)
    receipt = json.loads(raw)
    if not receipt['provisioned']:
        raise ValueError('Dashboard is not provisioned')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=args.output.parent, delete=False) as output:
        json.dump(receipt, output, indent=2)
        output.write('\n')
        temporary = Path(output.name)
    os.replace(temporary, args.output)
    queries = [q for panel in receipt['panels'] for q in panel['queries']]
    print(json.dumps({'uid':receipt['uid'], 'version':receipt['dashboard_version'],
        'panels':len(panels), 'queries':len(queries),
        'empty_queries':sum(not q['data']['result'] for q in queries),
        'panels_match':True, 'receipt':str(args.output)}))


if __name__ == '__main__':
    main()
