"""Read Frigate's declared/live pause and GPU requests; never change it."""
import argparse,json,subprocess,time
from pathlib import Path
from enrichment_repository import encoded
from rollout_io import seal

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
 cmd=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig')]
 value=json.loads(subprocess.check_output(cmd+['get','deployment,pods,cronjobs','-n','frigate','-o','json'],text=True,timeout=30))
 result={'observed':time.time(),'deployments':[],'pods':[],'cronjobs':[]}
 for x in value['items']:
  base={'name':x['metadata']['name']}
  if x['kind']=='Deployment':result['deployments'].append({**base,'desired':x['spec'].get('replicas',1),'ready':x['status'].get('readyReplicas',0),'available':x['status'].get('availableReplicas',0),'generation':x['metadata']['generation'],'observedGeneration':x['status'].get('observedGeneration')})
  if x['kind']=='Pod':result['pods'].append({**base,'phase':x['status']['phase'],'node':x['spec'].get('nodeName'),'gpu_requests':[c.get('resources',{}).get('limits',{}).get('nvidia.com/gpu',0) for c in x['spec']['containers']]})
  if x['kind']=='CronJob':result['cronjobs'].append({**base,'suspended':x['spec'].get('suspend',False)})
 main=[d for d in result['deployments'] if d['name']=='frigate']
 result['paused']=len(main)==1 and main[0]['desired']==0 and main[0]['ready']==0 and not any(p['phase'] in ('Running','Pending') and p['name'].startswith('frigate-') and not p['name'].startswith('frigate-ip-webhook-') for p in result['pods'])
 result['auxiliary_deployments']=[d for d in result['deployments'] if d['name']!='frigate']
 seal(args.output,encoded(result));print(json.dumps(result))

if __name__=='__main__':main()
