"""Read targeted refresh status and saved descriptions; no new model calls."""
import argparse,json
from pathlib import Path
from query_video_example import BOOT,remote

READ=BOOT+r'''
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 tasks=db.execute("SELECT kind,status,reason,payload->>'scope_id' FROM household_video_action_evaluation.rough_tasks WHERE profile=%s ORDER BY kind,scope",(p['profile'],)).fetchall()
 values=db.execute("SELECT r.result FROM household_video_action_evaluation.model_results r JOIN household_video_action_evaluation.rough_tasks t ON r.run='general-'||t.id WHERE t.profile=%s AND r.model='linked_generic_v1' ORDER BY t.kind,t.scope",(p['profile'],)).fetchall()
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig']
pods=json.loads(subprocess.check_output(k+['get','pods','-n','claudecodeui','-l','app=video-codex-agent','-o','json']))['items']
pod=next(x['metadata']['name'] for x in pods if x['status']['phase']=='Running' and x['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu')
code="import json,pathlib; p="+repr(p['worker_output'])+"; f=pathlib.Path(p)/'worker.log'; print(json.dumps({'log':f.read_text()[-2500:] if f.exists() else 'missing','complete':(pathlib.Path(p)/'refresh-complete.json').exists()}))"
worker=json.loads(subprocess.check_output(k+['exec','-i','-n','claudecodeui',pod,'-c','implementer','--','python3','-c',code]))
print(json.dumps({'tasks':tasks,'results':[v[0] for v in values],'worker':worker}))
'''
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--deployment',type=Path,required=True)
    args=parser.parse_args();plan=json.loads((args.deployment/'worker-plan.json').read_bytes())
    value=remote('pumped-piglet',READ,{'profile':plan['profile'],'worker_output':plan['output']})
    (args.deployment/'readback.json').write_text(json.dumps(value,indent=2))
    print(json.dumps({'tasks':value['tasks'],'worker':value['worker'],'descriptions':[{'scope':v['scope']['id'],'description':v['scope']['description']['value']} for v in value['results']]},indent=2))
