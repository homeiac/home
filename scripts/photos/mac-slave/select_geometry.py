"""Select a qualified Mac decoder after native drain; preserve all other workers.

Piglet retains canonical scheduling and indexing. A failed step leaves DRAIN
in place for replay rather than dispatching mismatched execution profiles.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shlex
import subprocess
import time


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def validate_profiles(old, new, geometry, clock_assembly=None):
    expected = json.loads(json.dumps(old))
    expected['code_sha256']['cricket.display_geometry'] = geometry
    if clock_assembly is not None:
        if (geometry!=old['code_sha256']['cricket.display_geometry']
                or not re.fullmatch('[a-f0-9]{64}',clock_assembly)):
            raise ValueError('clock_only_assembly_delta_required')
        expected['assembly_sha256']=clock_assembly
    if new != expected:
        raise ValueError('unrelated_execution_profile_change')


def validate_rpc(reference,selected,pin):
    """A worker can use only the exact immutable server script selected on Piglet."""
    if len(reference['sha256'])!=64 or any(c not in '0123456789abcdef' for c in reference['sha256']):
        raise ValueError('server_rpc_digest')
    expected='/var/lib/household-video/coordinator-v1/mac-slave/releases/'+reference['sha256']+'/server.py'
    if reference['path']!=expected or selected!=expected or pin!=reference['sha256']:
        raise ValueError('server_rpc_selection_changed')


def validate_drained(state, worker, now):
    if not 0 <= now - worker['received'] <= 30 or worker['running']:
        raise ValueError('worker_not_freshly_idle')
    for parent in state['parents']:
        for child in parent['children']:
            if child['state'] != 'no_interval' and not child.get('compute_reaped'):
                raise ValueError('owned_compute_not_reaped')
            if child['state'] not in ('released', 'no_interval', 'retained_native') and not child.get('accepted'):
                raise ValueError('owned_result_not_reconciled')


REMOTE = r'''
import copy,fcntl,hashlib,json,os,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/mac-slave');cfgpath=root/'config.json';journal=root/'schedule/scheduler.json';unit='household-video-mac-dispatch.service'
scope={};exec(compile(p['helpers'],'qualified-helpers','exec'),scope);digest=scope['digest'];validate_drained=scope['validate_drained'];validate_profiles=scope['validate_profiles']
if p.get('server_rpc'):
 import re
 start=subprocess.check_output(['systemctl','show',unit,'-p','ExecStart','--value'],text=True)
 selected=pathlib.Path(re.search(r'(/var/lib/household-video/coordinator-v1/mac-slave/releases/[a-f0-9]+/server.py)',start).group(1))
 scope['validate_rpc'](p['server_rpc'],str(selected),hashlib.sha256(selected.read_bytes()).hexdigest())
def read(path):return json.loads(path.read_bytes())
def save(path,value):
 raw=json.dumps(value,sort_keys=True,allow_nan=False).encode();tmp=path.with_suffix('.tmp')
 with tmp.open('wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
 tmp.replace(path)
def binding(cfg):
 return digest({'backends':{name:{'execution_profile':read(pathlib.Path(spec['runtime']['path']))['execution_profile'],'session_sha256':spec['session']['sha256']} for name,spec in cfg['backends'].items()},'processing_contract':cfg['processing_contract'],'policy':cfg['policy']})
folder=root/'geometry-upgrades'/(p.get('clock_assembly_sha256') or p['geometry_sha256']);folder.mkdir(parents=True,exist_ok=True)
if p['action']=='resume':
 cfg=read(cfgpath);rt=read(pathlib.Path(cfg['backends'][cfg['backend']]['runtime']['path']))
 if rt['execution_profile']!=p['profile'] or read(journal)['binding']!=binding(cfg):raise ValueError('selected_profile_or_binding_changed')
 if not (folder/'selected.json').exists():raise ValueError('selection_receipt_missing')
 (root/'DRAIN').unlink(missing_ok=True)
 print(json.dumps({'resumed':True,'observed':time.time()}));raise SystemExit(0)
if not (root/'DRAIN').exists():raise ValueError('drain_required')
props=subprocess.check_output(['systemctl','show',unit,'-p','KillMode','-p','TimeoutStopUSec'],text=True)
if 'KillMode=process' not in props or 'TimeoutStopUSec=infinity' not in props:raise ValueError('unsafe_stop_contract')
# Check before stopping, then again while holding the actual scheduler fence.
validate_drained(read(journal),read(root/'worker.json'),time.time())
subprocess.run(['systemctl','stop',unit],check=True)
try:
 with (journal.parent/'scheduler.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  cfg=read(cfgpath);state=read(journal);validate_drained(state,read(root/'worker.json'),time.time())
  backend=cfg['backend'];oldrt=read(pathlib.Path(cfg['backends'][backend]['runtime']['path']))
  if oldrt['execution_profile']==p['profile']:
   if state['binding']!=binding(cfg) or not (folder/'selection-intent.json').exists():raise ValueError('unqualified_existing_selection')
  else:
   if oldrt['execution_profile']!=p['old_profile']:raise ValueError('old_profile_changed')
   validate_profiles(p['old_profile'],p['profile'],p['geometry_sha256'],p.get('clock_assembly_sha256'))
   runtime={**oldrt,'execution_profile':p['profile']};runtimepath=folder/'runtime.json'
   if runtimepath.exists() and read(runtimepath)!=runtime:raise ValueError('immutable_runtime_changed')
   save(runtimepath,runtime);raw=runtimepath.read_bytes();new=copy.deepcopy(cfg)
   new['backends'][backend]['runtime']={'path':str(runtimepath),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
   intent=folder/'selection-intent.json'
   if intent.exists():
    expected=read(intent)
    if expected['old_config']!=cfg or expected['new_config']!=new or state['binding'] not in (binding(cfg),binding(new)):raise ValueError('selection_replay_changed')
   else:
    if state['binding']!=binding(cfg):raise ValueError('old_scheduler_binding')
    save(intent,{'old_config':cfg,'new_config':new,'old_binding':binding(cfg),'new_binding':binding(new),'observed':time.time()})
    save(folder/'scheduler-before.json',state)
   state['binding']=binding(new);save(journal,state);save(cfgpath,new)
  save(folder/'selected.json',{'observed':time.time(),'geometry_sha256':p['geometry_sha256'],'model_signals':0,'other_services_changed':0})
finally:
 cfg=read(cfgpath)
 if read(journal)['binding']==binding(cfg):subprocess.run(['systemctl','start',unit],check=True)
print(json.dumps({'selected':str(folder),'drain_retained':True,'observed':time.time()}))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepared', type=Path, default=Path('/private/tmp/video-mac-geometry-prepared.json'))
    args = parser.parse_args()
    receipt = json.loads(args.prepared.read_bytes()); destination = Path(receipt['destination'])
    agent_path = Path(receipt['agent']); config_path = destination/'config.json'
    cfg = json.loads(config_path.read_bytes())
    if hashlib.sha256(config_path.read_bytes()).hexdigest() != receipt['new_config_sha256']:
        raise ValueError('prepared_config_pin')
    validate_profiles(receipt['old_profile'], cfg['execution_profile'], receipt['geometry_sha256'],receipt.get('clock_assembly_sha256'))
    prepared_agent = (destination/'agent.plist').read_bytes()
    current_agent = agent_path.read_bytes()
    if current_agent != prepared_agent and hashlib.sha256(current_agent).hexdigest() != receipt['agent_sha256']:
        raise ValueError('selected_agent_changed')
    # Compile only pure validation helpers into the server-side installer.
    import inspect
    helpers = 'import hashlib,json,re\n' + '\n'.join(inspect.getsource(f) for f in (digest, validate_profiles, validate_drained, validate_rpc))
    packet = {**receipt, 'helpers': helpers, 'action': 'select'}
    def remote(action):
        packet['action'] = action
        result = subprocess.run(cfg['ssh']+[shlex.join(['/usr/bin/python3','-c',REMOTE])], input=json.dumps(packet), capture_output=True, text=True)
        if result.returncode:
            Path('/private/tmp/video-mac-geometry-selection-error.txt').write_text(result.stderr)
            raise RuntimeError(result.stderr.strip())
        return json.loads(result.stdout)
    server = remote('select')
    # No active process group may be abandoned, even if progress says idle.
    from worker import group_absent
    root = Path(cfg['root'])
    progress = json.loads((root/'progress.json').read_bytes())
    if progress['running'] or not 0 <= time.time()-progress['observed'] <= 30:
        raise ValueError('local_worker_not_freshly_idle')
    for path in (root/'jobs').glob('*/process.json'):
        state=json.loads(path.read_bytes())
        if type(state.get('pid')) is not int or not group_absent(state['pid']):
            raise ValueError('local_owned_group_not_reaped')
    domain = 'gui/'+str(os.getuid())
    if current_agent != prepared_agent:
        (destination/'previous-agent.plist').write_bytes(current_agent)
        subprocess.run(['launchctl','bootout',domain,str(agent_path)],check=True)
        with (root/'worker.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if agent_path.read_bytes()!=current_agent:raise ValueError('local_selection_raced')
            agent_path.write_bytes(prepared_agent)
        subprocess.run(['launchctl','bootstrap',domain,str(agent_path)],check=True)
    resumed = remote('resume')
    result={'observed':time.time(),'geometry_sha256':receipt['geometry_sha256'],'server':server,'resume':resumed,'model_signals':0,'other_services_changed':0}
    (destination/'selected.json').write_text(json.dumps(result));Path('/private/tmp/video-mac-geometry-selected.json').write_text(json.dumps(result));print(json.dumps(result))


if __name__ == '__main__':
    main()
