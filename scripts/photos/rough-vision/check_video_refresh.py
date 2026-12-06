"""Read targeted refresh status and saved descriptions; no new model calls."""
import argparse,json
from collections import Counter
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
def identity_coverage(value: dict) -> dict:
    """Summarize stored native identity evidence by scope without exposing face IDs."""
    links = value['shared'].get('native_face_links', [])
    return {'scope':value['scope']['id'],
            'person_links':dict(Counter(link.get('evidence_scope','retained_frame')
                                        for link in links if link.get('person_id'))),
            'original_person_names':sorted({link['person_name'] for link in links
                                            if link.get('person_name')})}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--deployment',type=Path,required=True)
    parser.add_argument('--identity-only',action='store_true',help='Print link coverage without descriptions or worker logs')
    args=parser.parse_args();plan=json.loads((args.deployment/'worker-plan.json').read_bytes())
    value=remote('pumped-piglet',READ,{'profile':plan['profile'],'worker_output':plan['output']})
    (args.deployment/'readback.json').write_text(json.dumps(value,indent=2))
    if args.identity_only:
        print(json.dumps({'tasks':value['tasks'],'complete':value['worker']['complete'],
                          'scopes':[identity_coverage(v) for v in value['results']]},indent=2))
        raise SystemExit(0)
    print(json.dumps({'tasks':value['tasks'],'worker':value['worker'],'descriptions':[{'scope':v['scope']['id'],'description':v['scope']['description']['value']} for v in value['results']]},indent=2))
