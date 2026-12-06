#!/usr/bin/env python3
"""Verify deployment identity and current search behavior without media output."""
import argparse,json,os,urllib.request,urllib.error
from pathlib import Path
from datetime import datetime,timezone
from provision_k8s import KUB,run
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--token-file',type=Path,required=True);a=p.parse_args()
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
run(KUB+['rollout','status','deployment/video-summary','-n','video-summary','--timeout=180s'],timeout=190)
deployment=json.loads(run(KUB+['get','deployment','video-summary','-n','video-summary','-o','json']))
pods=json.loads(run(KUB+['get','pods','-n','video-summary','-l','app=video-summary','-o','json']))['items']
flux=json.loads(run(KUB+['get','kustomization','flux-system','-n','flux-system','-o','json']))
headers={'Authorization':'Bearer '+a.token_file.read_text().strip(),'Content-Type':'application/json'}
base='https://video-summary.app.home.panderosystems.com'
with urllib.request.urlopen(urllib.request.Request(base+'/v1/search-schema',headers=headers),timeout=15) as response:schema=json.load(response)
try:
 with urllib.request.urlopen(urllib.request.Request(base+'/v1/search',headers=headers,data=b'{"query":"all videos","limit":1}'),timeout=150) as response:
  body=json.load(response);result={'status':response.status,'query_status':body.get('status'),'result_count':body.get('result_count')}
except urllib.error.HTTPError as e:result={'status':e.code,**json.load(e)}
print(json.dumps({'observed_at':datetime.now(timezone.utc).isoformat(),'flux_ready':any(c['type']=='Ready' and c['status']=='True' for c in flux['status']['conditions']),'flux_revision':flux['status']['lastAppliedRevision'],
 'desired_image':deployment['spec']['template']['spec']['containers'][0]['image'],
 'pods':[{'phase':x['status']['phase'],'images':[c['imageID'] for c in x['status'].get('containerStatuses',[])],
         'ready':bool(x['status'].get('containerStatuses')) and all(c['ready'] for c in x['status'].get('containerStatuses',[]))} for x in pods if not x['metadata'].get('deletionTimestamp')],
 'search_configured':schema['search_configured'],'search_request':result},indent=2))
