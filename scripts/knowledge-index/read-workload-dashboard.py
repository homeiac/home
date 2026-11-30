#!/usr/bin/env python3
"""Read the served Grafana dashboard and evaluate selected panels against its data source."""
import argparse
import json
import os
from pathlib import Path
import subprocess

# PromQL label_replace uses numeric capture groups; only names identify Grafana variables.
TEMPLATE_VARIABLE = r'\$\{([A-Za-z_]\w*)(?::\w+)?\}|\$([A-Za-z_]\w*)'

# The sidecar already connects to Grafana. Keep its authentication inside the pod.
READ = "TEMPLATE_VARIABLE = " + repr(TEMPLATE_VARIABLE) + "\n" + r"""
import base64,json,os,re,sys,urllib.parse,urllib.request
uid, ids, overrides, cutoff = json.load(sys.stdin)
base = 'http://localhost:3000'
auth = base64.b64encode((os.environ['REQ_USERNAME']+':'+os.environ['REQ_PASSWORD']).encode()).decode()
def get(path):
    request = urllib.request.Request(base+path,headers={'Authorization':'Basic '+auth,'X-Grafana-Org-Id':'1'})
    with urllib.request.urlopen(request,timeout=20) as response:
        return json.load(response)
served = get('/api/dashboards/uid/'+urllib.parse.quote(uid,safe=''))
dashboard = served['dashboard']
variables = {'__rate_interval':'5m','__interval':'1m','__range':'24h','__range_s':'86400'}
for item in dashboard.get('templating',{}).get('list',[]):
    v = item.get('current',{}).get('value')
    if not v or v == '$__all' or v == ['$__all']:
        v = item.get('allValue') or '.*'
    if isinstance(v,list):
        v = '|'.join(map(re.escape,v))
    variables[item['name']] = str(v)
variables.update(overrides)
def expand(m):
    key=m[1] or m[2]
    if key not in variables: raise ValueError('Unresolved dashboard variable '+key)
    return variables[key]
def walk(panels):
    for panel in panels:
        yield panel
        yield from walk(panel.get('panels',[]))
results=[]
for panel in walk(dashboard['panels']):
    if ids and panel['id'] not in ids: continue
    entry={'id':panel['id'],'title':panel['title'],'type':panel['type'],'targets':[]}
    results.append(entry)
    if not ids: continue
    for t in panel.get('targets',[]):
        if not t.get('expr') or t.get('hide'): continue
        ds=t.get('datasource') or panel.get('datasource')
        if not isinstance(ds,dict) or ds.get('type')!='prometheus': continue
        expr=re.sub(TEMPLATE_VARIABLE,expand,t['expr'])
        params={'query':expr,'time':cutoff}
        route='/api/datasources/proxy/uid/'+urllib.parse.quote(ds['uid'],safe='')+'/api/v1/query?'
        raw=get(route+urllib.parse.urlencode(params))
        if raw['status']!='success': raise ValueError('Data source query failed')
        series=raw['data']['result']
        entry['targets'].append({'ref':t['refId'],'expr':expr,'series':series})
if ids and set(ids)-{p['id'] for p in results}: raise ValueError('Panel missing from served dashboard')
print(json.dumps({'uid':uid,'version':dashboard.get('version'),'cutoff_seconds':cutoff,'panels':results}))
"""

def main() -> None:
    """List panels or run their current instant Prometheus queries at a common cutoff."""
    import time
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uid", default="knowledge-index")
    parser.add_argument("--panel", type=int, action="append", default=[])
    parser.add_argument("--variable", metavar="NAME=VALUE", action="append", default=[])
    parser.add_argument("--at", type=float, default=None, help="Unix seconds, defaults to now")
    args = parser.parse_args()
    variables = dict(v.split("=", 1) for v in args.variable)
    kubeconfig = os.environ.get("KUBECONFIG") or str(Path.home() / "kubeconfig")
    subprocess.run(
        ["kubectl", "--kubeconfig", kubeconfig, "-n", "monitoring", "exec", "-i",
         "deployment/kube-prometheus-stack-grafana", "-c", "grafana-sc-dashboard", "--", "python", "-c", READ],
        input=json.dumps([args.uid, args.panel, variables, args.at if args.at is not None else time.time()]),
        text=True, check=True, timeout=180,
    )

if __name__ == "__main__":
    main()
