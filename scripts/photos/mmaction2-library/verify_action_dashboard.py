"""Evaluate proposed panels through Grafana's actual datasource, without deploying them."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

POD = r'''import base64,json,os,sys,time,urllib.parse,urllib.request
p=json.load(sys.stdin);auth=base64.b64encode((os.environ['REQ_USERNAME']+':'+os.environ['REQ_PASSWORD']).encode()).decode()
def get(path):
 request=urllib.request.Request('http://localhost:3000'+path,headers={'Authorization':'Basic '+auth,'X-Grafana-Org-Id':'1'})
 with urllib.request.urlopen(request,timeout=15) as response:return json.load(response)
served=get('/api/dashboards/uid/household-video-daft')['dashboard'];cutoff=time.time();results=[]
for panel in p['panels']:
 for target in panel.get('targets',[]):
  if not target.get('expr'):continue
  ds=target.get('datasource') or panel['datasource']
  route='/api/datasources/proxy/uid/'+urllib.parse.quote(ds['uid'],safe='')+'/api/v1/query?'
  result=get(route+urllib.parse.urlencode({'query':target['expr'],'time':cutoff}))
  if result.get('status')!='success':raise ValueError('grafana_query_failed')
  results.append({'panel':panel['id'],'title':panel['title'],'expr':target['expr'],'series':result['data']['result']})
print(json.dumps({'observed':cutoff,'served_version':served.get('version'),'new_panels_served':all(p['id'] in {s['id'] for s in served['panels']} for p in p['panels']),
 'served_panel_ids':[p['id'] for p in served['panels']],'draft_sha256':p['sha256'],'queries':results}))'''

READ = r'''import json,subprocess,sys
p=json.load(sys.stdin)
command=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=20s','-n','monitoring','exec','-i','deploy/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard','--','python','-c',p.pop('code')]
result=subprocess.run(command,input=json.dumps(p),text=True,capture_output=True,check=True,timeout=25)
print(result.stdout)'''

if __name__=='__main__':
    path=Path(__file__).resolve().parents[1]/'daft-results/private/dashboard.json';raw=path.read_bytes();dashboard=json.loads(raw)
    result=remote('pumped-piglet',READ,{'code':POD,'panels':[p for p in dashboard['panels'] if 100<=p['id']<=115],
                                    'sha256':hashlib.sha256(raw).hexdigest()})
    Path('/private/tmp/mmaction2-evidence/dashboard-query-readback.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='queries'} | {'queries':len(result['queries']),
        'cards':[{k:q[k] for k in ('panel','title','series')} for q in result['queries'] if 101<=q['panel']<=106]}))
