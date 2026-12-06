"""Stop a backfill launcher only while it has admitted no description tasks.

Native face operations may finish independently and are idempotent on resume.
Never stop a launcher once description task admission has begun.
"""
import argparse,json
from pathlib import Path
from query_video_example import BOOT,remote

STOP=BOOT+r'''
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig']
pods=json.loads(subprocess.check_output(k+['get','pods','-n','claudecodeui','-l','app=video-codex-agent','-o','json']))['items']
pod=next(x['metadata']['name'] for x in pods if x['status']['phase']=='Running' and x['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu')
prefix=k+['exec','-i','-n','claudecodeui',pod,'-c','implementer','--','python3','-c']
code="import os,signal,pathlib,json; p="+repr(p)+"; cmd=(pathlib.Path('/proc')/str(p['pid'])/'cmdline').read_bytes().decode().split('\\0'); assert any(x.endswith('/general_scale_worker.py') for x in cmd); plan=json.loads(pathlib.Path(cmd[-2]).read_bytes()); assert plan['profile']==p['profile'] and plan['output']==p['output']; os.kill(p['pid'],signal.SIGSTOP); print('{}')"
subprocess.run(prefix+[code],check=True,capture_output=True)
signal_name='SIGCONT'
try:
 with database() as db:
  db.execute('SET TRANSACTION READ ONLY')
  db.execute("SET LOCAL statement_timeout='10s'")
  count=db.execute('SELECT count(*) FROM household_video_action_evaluation.rough_tasks WHERE profile=%s',(p['profile'],)).fetchone()[0]
 signal_name='SIGCONT' if count else 'SIGKILL'
finally:
 subprocess.run(prefix+["import os,signal;os.kill("+str(p['pid'])+",signal."+signal_name+")"],check=True,capture_output=True)
print(json.dumps({'stopped':not count,'description_tasks':count}))
'''
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--deployment',type=Path,required=True)
    args=parser.parse_args();root=args.deployment
    plan=json.loads((root/'worker-plan.json').read_bytes());launch=json.loads((root/'active-launch.json' if (root/'active-launch.json').exists() else root/'execution/detached.json').read_bytes())
    print(json.dumps(remote('pumped-piglet',STOP,{'profile':plan['profile'],'pid':launch['pid'],'output':plan['output']})))
