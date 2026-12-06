"""Run a frozen Daft task in the existing signed-in Piglet pod.

Stages code and a plan under its persistent volume. An optional detached worker
continues in the current pod after client disconnect; it needs relaunch on pod
replacement. The stopped agent's control files are left alone.
"""
import argparse,base64,hashlib,json,subprocess,time
from pathlib import Path
from enrichment_repository import encoded,digest
from rollout_io import seal

STAGE=r'''
import base64,hashlib,json,os,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path('/state/rough-general/releases')/p['revision']
for name,data in p['files'].items():
 relative=pathlib.PurePosixPath(name)
 if relative.is_absolute() or '..' in relative.parts:raise ValueError('bundle_path')
 path=root/name;raw=base64.b64decode(data,validate=True)
 if hashlib.sha256(raw).hexdigest()!=p['hashes'][name]:raise ValueError('bundle_hash')
 path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists() and path.read_bytes()!=raw:raise ValueError('immutable_worker_bundle')
 if not path.exists():
  with path.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
print(json.dumps({'root':str(root),'revision':p['revision']}))
'''

DETACH = r'''
import json, pathlib, subprocess, sys
packet = json.load(sys.stdin)
output = pathlib.Path(packet['output'])
output.mkdir(parents=True, exist_ok=True, mode=0o700)
with (output / 'worker.log').open('ab' if packet.get('resume') else 'xb') as log:
    child = subprocess.Popen(packet['command'], stdin=subprocess.DEVNULL,
                             stdout=log, stderr=log, start_new_session=True)
print(json.dumps({'pid':child.pid, 'log':str(output / 'worker.log')}))
'''

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--detach',action='store_true')
    parser.add_argument('--stage-only',action='store_true',help='Stage for native service supervision without launching')
    parser.add_argument('--resume',action='store_true',help='Append to the durable worker log; worker locks prevent duplicate runners')
    args=parser.parse_args()
    repo=Path(__file__).resolve().parents[3];plan=json.loads(args.plan.read_bytes())
    if plan['physical_host']!='Piglet' or not plan['output'].startswith('/state/rough-general/attempts/'):
        raise ValueError('piglet_plan_required')
    files={str(Path('scripts/photos/rough-vision')/name):Path(__file__).with_name(name).read_bytes() for name in (
        'general_scale_worker.py','enrichment_client.py','enrichment_repository.py','general_scale_telemetry.py',
        'rollout_io.py','rollout_contract.py','rollout_telemetry.py','subscription_adapter.py',
        'run_video_backfill.py','run_backfill_fleet.py','repair_video_face_identities.py','query_video_example.py')}
    for name in ('scripts/photos/server-migration/start_handoff.py','proxmox/inventory.txt'):files[name]=(repo/name).read_bytes()
    files['worker-plan.json']=encoded(plan)
    hashes={n:hashlib.sha256(raw).hexdigest() for n,raw in files.items()};revision=digest(hashes)
    cmd=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig')]
    pods=json.loads(subprocess.check_output(cmd+['get','pods','-n','claudecodeui','-l','app=video-codex-agent','-o','json'],text=True))['items']
    pods=[p for p in pods if p['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu' and p['status']['phase']=='Running']
    if len(pods)!=1:raise ValueError('one_piglet_pod_required')
    pod=pods[0]['metadata']['name'];prefix=cmd+['exec','-i','-n','claudecodeui',pod,'-c','implementer','--']
    staged=subprocess.run(prefix+['python3','-c',STAGE],input=json.dumps({'revision':revision,'hashes':hashes,'files':{n:base64.b64encode(raw).decode() for n,raw in files.items()}}),capture_output=True,text=True,check=True,timeout=60)
    root=json.loads(staged.stdout)['root']
    receipt={'root':root,'revision':revision,'files':hashes,'pod':pod,'pod_uid':pods[0]['metadata']['uid'],
             'physical_host':'Piglet','plan_sha256':hashlib.sha256(args.plan.read_bytes()).hexdigest()}
    seal(args.output/'deployment.json',encoded(receipt))
    python='/state/rough-general/runtime/daft-0.7.26-otel-1.45.2/venv/bin/python'
    command=['env','PATH=/state/bin:/usr/local/bin:/usr/bin:/bin','HOME=/state/home',
        'CODEX_HOME=/state/implementer/.codex',python,root+'/scripts/photos/rough-vision/general_scale_worker.py',root+'/worker-plan.json']
    if args.stage_only:
        seal(args.output/'command.json',encoded(command))
        print(json.dumps({'staged':True,'revision':revision}))
        return
    if args.detach:
        launched=subprocess.run(prefix+['python3','-c',DETACH],
            input=json.dumps({'command':command, 'output':plan['output'],'resume':args.resume}),
            capture_output=True,text=True,check=True,timeout=30)
        result=json.loads(launched.stdout)
        seal(args.output/'detached.json',encoded(result))
        print(json.dumps(result))
        return
    start=time.monotonic();run=subprocess.run(prefix+command,capture_output=True,text=True,timeout=1100)
    seal(args.output/'execution.json',encoded({'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr,'seconds':time.monotonic()-start}))
    print(json.dumps({'exit':run.returncode,'root':root,'output':str(args.output),'stdout':run.stdout[-4000:]}))
    if run.returncode:raise RuntimeError('piglet_worker_failed_see_receipt')

if __name__=='__main__':main()
