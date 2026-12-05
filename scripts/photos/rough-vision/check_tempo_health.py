"""Read Tempo readiness, termination and endpoint facts without a restart."""
import argparse,json,subprocess,time
from pathlib import Path
from rollout_io import seal
from enrichment_repository import encoded

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 cmd=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'-n','monitoring']
 data=json.loads(subprocess.check_output(cmd+['get','pods,deployments,services,endpointslices','-o','json'],text=True))
 result={'observed':time.time(),'items':[]}
 for x in data['items']:
  if 'photo-tempo' not in x['metadata']['name'] and x['metadata'].get('labels',{}).get('kubernetes.io/service-name')!='photo-tempo':continue
  row={'kind':x['kind'],'name':x['metadata']['name'],'status':x.get('status')}
  if x['kind']=='Pod':
   row['node']=x['spec'].get('nodeName');row['resources']=[c.get('resources') for c in x['spec']['containers']]
   log=subprocess.run(cmd+['logs',x['metadata']['name'],'--tail=25'],capture_output=True,text=True,timeout=20)
   row['logs']={'exit':log.returncode,'stdout':log.stdout,'stderr':log.stderr}
  if x['kind']=='Service':row['selector']=x['spec'].get('selector')
  if x['kind']=='EndpointSlice':row.update(endpoints=x.get('endpoints'),ports=x.get('ports'))
  result['items'].append(row)
 seal(a.output,encoded(result));print(json.dumps(result))

if __name__=='__main__':main()
