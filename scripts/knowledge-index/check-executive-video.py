"""Evaluate candidate Knowledge Index executive video queries in live Prometheus."""
import argparse,json,os,subprocess
from pathlib import Path
CODE=r'''import base64,json,os,sys,time,urllib.parse,urllib.request
queries=json.load(sys.stdin);cutoff=time.time();auth=base64.b64encode((os.environ['REQ_USERNAME']+':'+os.environ['REQ_PASSWORD']).encode()).decode();out=[]
for ident,title,expr in queries:
 url='http://localhost:3000/api/datasources/proxy/uid/prometheus/api/v1/query?'+urllib.parse.urlencode({'query':expr,'time':cutoff})
 req=urllib.request.Request(url,headers={'Authorization':'Basic '+auth,'X-Grafana-Org-Id':'1'})
 with urllib.request.urlopen(req,timeout=20) as response:result=json.load(response)
 if result['status']!='success':raise ValueError('query_failed')
 out.append({'id':ident,'title':title,'series':[{'labels':s['metric'],'value':s['value'][1]} for s in result['data']['result']]})
print(json.dumps({'cutoff':cutoff,'queries':out}))
'''
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--dashboard',type=Path,required=True);args=parser.parse_args();dashboard=json.loads(args.dashboard.read_bytes());queries=[]
 for p in dashboard['panels']:
  if p['id'] in (9101,9102,9103,9104,9106,9114,9115,9116,9117,9122,9123,9124,9125,9126):
   for t in p.get('targets',[]):
    if 'household_video_' in t['expr']:queries.append([p['id'],p['title'],t['expr']])
 result=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'-n','monitoring','exec','-i','deployment/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard','--','python','-c',CODE],input=json.dumps(queries),capture_output=True,text=True)
 if result.returncode:raise SystemExit(result.stderr)
 Path('/private/tmp/knowledge-executive-candidate-values.json').write_text(result.stdout);print(result.stdout)
if __name__=='__main__':main()
