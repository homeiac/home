"""Read Daft backfill progress from durable receipts and PostgreSQL."""
import argparse,json
from pathlib import Path
from query_video_example import BOOT,remote

READ=BOOT+r'''
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 tasks=db.execute("SELECT kind,status,count(*) FROM household_video_action_evaluation.rough_tasks WHERE profile=%s GROUP BY 1,2 ORDER BY 1,2",(p['profile'],)).fetchall()
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig']
pods=json.loads(subprocess.check_output(k+['get','pods','-n','claudecodeui','-l','app=video-codex-agent','-o','json']))['items']
pod=next(x['metadata']['name'] for x in pods if x['status']['phase']=='Running' and x['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu')
code="""import collections,json,pathlib
p=PACKET;root=pathlib.Path(p['output']);counts=collections.Counter();failed=[];details=[]
for kind in ('faces','descriptions'):
 for folder in (root/kind).glob('*'):
  done=folder/'complete.json'
  if done.exists():
   v=json.loads(done.read_bytes());counts[kind+'/'+v['status']]+=1
  elif list(folder.glob('failure-*.json')):
   v=json.loads(sorted(folder.glob('failure-*.json'))[-1].read_bytes());counts[kind+'/needs_review']+=1
   log=folder/'worker.log';v['log_tail']=log.read_text()[-1800:] if log.exists() else '';failed.append(v)
  else:counts[kind+'/running']+=1
  if kind=='faces' and not (folder/'identity-sync.json').exists():
   log=folder/'worker.log';details.append({'asset':folder.name,'log_tail':log.read_text()[-1100:] if log.exists() else ''})
log=root/'worker.log';process=pathlib.Path('/proc/'+str(p['pid']));alive=process.exists() and process.joinpath('stat').read_text().split(') ')[1][0]!='Z'
print(json.dumps({'counts':dict(counts),'failures':failed,'finished':(root/'backfill-complete.json').exists(),
 'process_alive':alive,'face_identity_synced':len(list((root/'faces').glob('*/identity-sync.json'))),
 'face_details':details,'log_tail':log.read_text()[-1800:] if log.exists() else ''}))
""".replace('PACKET',repr(p))
worker=json.loads(subprocess.check_output(k+['exec','-i','-n','claudecodeui',pod,'-c','implementer','--','python3','-c',code]))
print(json.dumps({'profile':p['profile'],'tasks':tasks,'worker':worker}))
'''
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--deployment',type=Path,required=True)
    args=parser.parse_args();plan=json.loads((args.deployment/'worker-plan.json').read_bytes())
    launch=json.loads((args.deployment/'active-launch.json' if (args.deployment/'active-launch.json').exists() else args.deployment/'execution/detached.json').read_bytes())
    value=remote('pumped-piglet',READ,{'profile':plan['profile'],'output':plan['output'],'pid':launch['pid']})
    (args.deployment/'progress.json').write_text(json.dumps(value,indent=2));print(json.dumps(value,indent=2))
