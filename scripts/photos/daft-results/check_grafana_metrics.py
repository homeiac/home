"""Query Daft metrics through Grafana's actual Prometheus data source."""
import json
import argparse
import os
from pathlib import Path
import subprocess
from check_api import kubectl_command

READ=r'''import base64,json,os,sys,urllib.parse,urllib.request
auth=base64.b64encode((os.environ['REQ_USERNAME']+':'+os.environ['REQ_PASSWORD']).encode()).decode()
expr=json.load(sys.stdin)
request=urllib.request.Request('http://localhost:3000/api/datasources/proxy/uid/prometheus/api/v1/query?'+urllib.parse.urlencode({'query':expr}),headers={'Authorization':'Basic '+auth,'X-Grafana-Org-Id':'1'})
with urllib.request.urlopen(request,timeout=15) as response:print(response.read().decode())'''

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--query',default='count by (__name__) (last_over_time({__name__=~"daft_.*"}[6h]))')
    args=parser.parse_args()
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    p=subprocess.run(kubectl_command()+['--request-timeout=15s','-n','monitoring','exec','-i','deployment/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard','--','python','-c',READ],env=env,input=json.dumps(args.query),capture_output=True,text=True,timeout=25)
    result={'exit':p.returncode,'data':json.loads(p.stdout) if p.returncode==0 else None,'error':p.stderr}
    (Path(__file__).parent/'private/grafana-metrics.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
