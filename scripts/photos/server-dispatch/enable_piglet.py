"""Add the already-qualified Piglet backend; preserve all existing remote jobs."""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess

REMOTE = r'''
import copy,fcntl,hashlib,json,os,pathlib,subprocess,sys,time
p=json.load(sys.stdin);s=pathlib.Path('/var/lib/household-video/coordinator-v1');folder=s/'piglet-runtime'
scope={};exec(compile(p['expansion'],'backend_expansion.py','exec'),scope)
path=s/'provider-config.json';oldraw=path.read_bytes();old=json.loads(oldraw);backend='pumped-piglet-vm105/cuda'
if backend in old['backends']:
 print(json.dumps({'already_enabled':True,'backend':backend}));sys.exit(0)
stage=json.loads((folder/'dispatch-stage.json').read_bytes());state=json.loads((folder/'state.json').read_bytes())
native=stage['native_release']
for name,pin in native['files'].items():
 if hashlib.sha256((pathlib.Path(native['path'])/name).read_bytes()).hexdigest()!=pin:raise ValueError('native_dependency_changed')
sys.path.insert(0,native['path'])
from photo_geometry.remote_transport import Transport,Target
from photo_geometry.chunk_guard import save
t=Transport(Target.PUMPED_PIGLET,pathlib.Path(old['inventory']))
_,raw=t.execute(['/usr/bin/python3','-c',"import pathlib;print((pathlib.Path('/opt/household-video-piglet/qualification/qualification.json')).read_text())"])
q=json.loads(raw)
if q['backend']!=backend or q['chunks']!=2 or q['samples']!=128 or not all(q.get(k) is True for k in ('generated_only','all_owned_children_reaped','original_pts_correspondence','join_replay_identical','source_version_unchanged')):raise ValueError('qualification_incomplete')
if any(v for kind in ('replay_stage_deltas','join_stage_deltas') for stages in q[kind].values() for v in stages.values()):raise ValueError('replay_recomputed')
rt=copy.deepcopy(state['runtime']);prior=old['backends']['chief-horse-host/cpu'];origin=rt['module_root'].split('/scripts/knowledge-index')[0];worker='/opt/household-video-piglet/worker'
rt.update(module_root=worker+'/scripts/knowledge-index',perf_root=worker+'/scripts/perf',execution_profile=q['execution_profile'],qualification_sha256=hashlib.sha256(raw if isinstance(raw,bytes) else raw.encode()).hexdigest())
rt['environment']['HOUSEHOLD_ORT_CUDA']='1'
rt['native_guard']={'module_root':stage['remote_native'],'sha256':native['files']['photo_geometry/chunk_guard.py']}
pins={name.replace(origin,worker,1):pin for name,pin in state['files'].items() if not name.endswith('/qualify_generated_chunks.py')}
pins[rt['module_root']+'/cricket/independent_chunks.py']=q['core_sha256']
pins.update({str(pathlib.PurePosixPath(stage['remote_native'])/name):pin for name,pin in native['files'].items()})
verify="import hashlib,json,pathlib,sys;p=json.loads(sys.argv[1]);\nfor name,pin in p.items():\n f=pathlib.Path(name)\n if f.resolve()!=f or hashlib.file_digest(f.open('rb'),'sha256').hexdigest()!=pin:raise ValueError('runtime_changed:'+name)\nprint(json.dumps({'verified':len(p)}))"
t.execute(['/usr/bin/python3','-c',verify,json.dumps(pins)],timeout=60)
argv=[rt['python'],'-m','cricket.independent_chunks','--qualify-profile']
for key in ('person_models','pose_models','ffmpeg','ffprobe'):argv+=['--'+key.replace('_','-'),rt[key]]
env=['/usr/bin/env','HOUSEHOLD_ORT_CUDA=1','PYTHONDONTWRITEBYTECODE=1','PYTHONPATH='+rt['module_root']+':'+rt['perf_root']]
_,profile=t.execute(env+argv,timeout=60)
if json.loads(profile)!=q['execution_profile']:raise ValueError('qualified_profile_changed')
def ref(f):
 raw=f.read_bytes();return {'path':str(f),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
release=folder/('dispatch-'+hashlib.sha256(json.dumps(rt,sort_keys=True).encode()).hexdigest()[:16]);release.mkdir(mode=0o700,exist_ok=True)
save(release/'runtime.json',rt)
session=json.loads(pathlib.Path(prior['session']['path']).read_bytes())
def rename(v):
 if isinstance(v,dict):return {rename(k):rename(x) for k,x in v.items()}
 if isinstance(v,list):return [rename(x) for x in v]
 return backend if v=='chief-horse-host/cpu' else v
session=rename(session);session['run_id']='household-piglet-'+stage['run_id'];save(release/'session.json',session)
new=copy.deepcopy(old);spec=copy.deepcopy(prior)
spec.update(runtime=ref(release/'runtime.json'),session=ref(release/'session.json'),runtime_pins=pins,
 cache_rpc={'module_root':stage['remote_native'],'files':native['files']},offered_increment=len(q['worker_first']),
 admission_basis={'mode':'existing concurrent GPU qualification','qualification_sha256':rt['qualification_sha256'],'not_capacity_ceiling':True})
new['backends'][backend]=spec;new['registered_backends']=sorted(set(new['registered_backends'])|{backend})
new['dispatch_release']=native
new.setdefault('backend_releases',{})[backend]=native
new.setdefault('backend_python',{})[backend]=stage['python']
save(release/'prepared-config.json',new)
if not p['activate']:
 print(json.dumps({'prepared':str(release),'backend':backend,'slots':spec['offered_increment'],'services_changed':False}));sys.exit(0)
unit='household-video-chunks.service'
props=subprocess.check_output(['systemctl','show',unit,'-p','KillMode','-p','TimeoutStopUSec'],text=True)
if 'KillMode=process' not in props or 'TimeoutStopUSec=infinity' not in props:raise ValueError('unsafe_controller_stop')
subprocess.run(['systemctl','stop',unit],check=True)
try:
 root=pathlib.Path(old['root']);lock=(root/'schedule/scheduler.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 jp=root/'schedule/scheduler.json';rp=root/'intake-reservations.json';backups={path:oldraw,jp:jp.read_bytes(),rp:rp.read_bytes()}
 archive=release/('activation-'+str(time.time_ns()));archive.mkdir(mode=0o700)
 try:
  if path.read_bytes()!=oldraw:raise ValueError('configuration_drift')
  runtimes={name:json.loads(pathlib.Path(v['runtime']['path']).read_bytes()) for name,v in new['backends'].items()}
  journal=json.loads(backups[jp]);updated,counts=scope['expand'](old,new,runtimes,journal,json.loads(backups[rp]),runtime_extension=True)
  for f,raw in backups.items():(archive/f.name).write_bytes(raw)
  save(jp,updated);save(rp,counts);save(path,new)
  save(archive/'receipt.json',{'observed':time.time(),'added':backend,'parents_preserved':len(journal['parents']),'remote_models_signalled':False})
 except BaseException:
  for f,raw in backups.items():
   temp=f.with_suffix('.rollback');temp.write_bytes(raw);temp.replace(f)
  raise
 finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
finally:subprocess.run(['systemctl','start',unit],check=True)
print(json.dumps({'activated':True,'backend':backend,'receipt':str(archive/'receipt.json')}))
'''

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--activate',action='store_true');args=parser.parse_args()
    here=Path(__file__).resolve().parent;repo=here.parents[2]
    address=re.search(r'^([0-9.]+)\s+# still-fawn\s*$',(repo/'proxmox/inventory.txt').read_text(),re.M).group(1)
    packet={'activate':args.activate,'expansion':(here/'backend_expansion.py').read_text()}
    cmd=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=still-fawn.maas','root@still-fawn.maas',shlex.join(['/usr/bin/python3','-c',REMOTE])]
    result=subprocess.run(cmd,input=json.dumps(packet),text=True,capture_output=True)
    receipt={'exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr}
    Path('/private/tmp/video-piglet-enable.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt));raise SystemExit(result.returncode)

if __name__=='__main__':main()
