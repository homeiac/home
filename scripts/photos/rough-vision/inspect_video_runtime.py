"""Read deployment process/plan metadata without emitting credentials or media."""
import json
from query_video_example import BOOT,remote

READ=BOOT+r'''
from pathlib import Path
result={}
for unit in ('household-mmaction-faces','household-mmaction-library'):
 result[unit]=subprocess.check_output(['systemctl','show',unit,'-p','ExecStart','-p','ActiveState'],text=True)
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig']
pods=json.loads(subprocess.check_output(k+['get','pods','-n','claudecodeui','-l','app=video-codex-agent','-o','json']))['items']
pod=next(x['metadata']['name'] for x in pods if x['status']['phase']=='Running' and x['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu')
code="""import json,pathlib
out=[]
for d in pathlib.Path('/proc').glob('[0-9]*'):
 try:
  cmd=(d/'cmdline').read_bytes().decode().split('\\0')
  if any(x.endswith('/general_scale_worker.py') for x in cmd):
   plan=pathlib.Path(cmd[-2]);v=json.loads(plan.read_bytes());out.append({'pid':int(d.name),'plan':str(plan),'owner':v['owner'],'release':v['release']['root'],'intake':v.get('intake_only',False),'lane':v.get('native_intake_lane'),'output':v['output']})
 except (OSError,ValueError,KeyError):pass
print(json.dumps(out))"""
result['pod']=pod
result['workers']=json.loads(subprocess.check_output(k+['exec','-i','-n','claudecodeui',pod,'-c','implementer','--','python3','-c',code]))
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 result['active_owners']=db.execute("SELECT owner,count(*) FROM household_video_action_evaluation.rough_tasks WHERE profile='general-daft-library-v1' AND status='running' GROUP BY owner").fetchall()
 result['target']=db.execute("SELECT profile,status,reason FROM household_video_action_evaluation.rough_campaign_sources WHERE asset=%s",(p['asset'],)).fetchall()
print(json.dumps(result))
'''
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--asset',required=True)
    print(json.dumps(remote('pumped-piglet',READ,vars(parser.parse_args())),indent=2))
