"""Select local Piglet control without signalling models or other services."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from activate_destination import S, BACKEND, add_local_transport, save, sha

def main():
    cfgpath=S/'provider-config.json';original=cfgpath.read_bytes();cfg=json.loads(original)
    add_local_transport(cfg)
    script=Path(__file__).with_name('controller.py');pin=sha(script);target=S/'controller-releases'/pin/'controller.py';target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(script.read_bytes())
    unit=Path('/etc/systemd/system/household-video-chunks.service');old=unit.read_text()
    changed,n=re.subn(r'/var/lib/household-video/coordinator-v1/controller-releases/[a-f0-9]{64}/controller.py',str(target),old)
    if n!=1:raise ValueError('controller_selection_shape')
    props=subprocess.check_output(['systemctl','show',unit.name,'-p','KillMode','-p','TimeoutStopUSec'],text=True)
    if 'KillMode=process' not in props or 'TimeoutStopUSec=infinity' not in props:raise ValueError('controller_stop_contract')
    subprocess.run(['systemctl','stop',unit.name],check=True)
    root=Path(cfg['root'])
    with (root/'schedule/scheduler.lock').open('r+b') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if cfgpath.read_bytes()!=original:raise ValueError('configuration_drift')
        sys.path.insert(0,cfg['dispatch_release']['path'])
        from photo_geometry.chunk_owner_client import Owner
        from photo_geometry.remote_transport import Target,Transport
        from photo_geometry.local_transport import configure
        from photo_geometry import chunk_cache,chunk_cache_rpc
        configure(Transport,Target)
        journal=root/'schedule/scheduler.json';state=json.loads(journal.read_bytes());retired=[]
        archive=root/'local-control-recovery';archive.mkdir(exist_ok=True)
        for path in list((root/'operations').glob('*/operation.json')):
            record=json.loads(path.read_bytes());op=record['operation'];error=path.parent/'operation-error.json'
            if op.get('operation')!='cache' or op.get('runtime',{}).get('backend')!=BACKEND or not error.exists():continue
            failure=json.loads(error.read_bytes())
            if failure.get('type')!='RuntimeError' or failure.get('reason')!='cache_host_writer_observation_failed':continue
            childlock=(path.parent/'fleet-control/child-owner.lock').open('r+b')
            try:
                fcntl.flock(childlock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                groups={int(x) for x in subprocess.check_output(['ps','-axo','pgid='],text=True).split()}
                for i in record['invocations']:
                    e=path.parent/'fleet-control/children'/i['id']/'exit.json';v=json.loads(e.read_bytes())
                    if v['invocation']!=i['id'] or v['process']['pid'] in groups:raise ValueError('prior_local_operation_not_closed')
                control=path.parent/'cache-control'
                with chunk_cache._owned(control):
                    cache=chunk_cache._read(control/'state.json')
                    if cache['phase']!='registered':raise ValueError('cache_already_started')
                    t=Transport(Target(op['runtime']['target']),Path(op['inventory']),run_id=op['run_id']);owner=Owner(op['owner'])
                    try:
                        identity=cache['identity']
                        def authority(context):
                            fresh=owner.source_authority(op['enrollment'])
                            return {'context_sha256':chunk_cache.resident.digest(context),'deadline':fresh['deadline']}
                        observed=chunk_cache._rpc(lambda action,packet:chunk_cache_rpc.artifact(t,op['cache_rpc'],action,packet),'inspect',identity,authority)
                        if observed['initialized']:raise ValueError('remote_cache_already_initialized')
                        cleanup=chunk_cache._writer(lambda t,i,s:chunk_cache_rpc.writer_proof(t,i,s,local_reaped=True),t,identity,cache)
                    finally:
                        if owner.close().get('all_reaped') is not True:raise ValueError('owner_cleanup_unknown')
                destination=archive/path.parent.name
                if destination.exists():raise ValueError('archive_collision')
                path.parent.rename(destination)
                enrollment=op['enrollment']['enrollment_id'];parents=[p for p in state['parents'] if p['enrollment_id']==enrollment]
                if len(parents)!=1:raise ValueError('parent_identity')
                parents[0]['caches'].pop(BACKEND,None)
                retired.append({'operation':path.parent.name,'cleanup':cleanup,'archive':str(destination)})
            finally:childlock.close()
        save(S/'relocation/local-route-schedule-before.json',json.loads(journal.read_bytes()));save(journal,state)
        (S/'relocation/local-route-config-before.json').write_bytes(original);save(cfgpath,cfg)
        (S/'relocation/local-route-unit-before').write_text(old);unit.write_text(changed)
    subprocess.run(['systemctl','daemon-reload'],check=True)
    subprocess.run(['systemctl','start',unit.name],check=True)
    save(S/'relocation/local-route-selected.json',{'observed':time.time(),'controller_sha256':pin,'retired':retired,'model_signals':0,'other_service_changes':0})

if __name__=='__main__':main()
