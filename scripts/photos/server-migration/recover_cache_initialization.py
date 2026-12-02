"""Finish only an interrupted, empty selected cache initialization under native fences.

No claim reset, media transfer, model launch, or live release patch. The ordinary
controller resumes the same cache operation after its exact directory exists.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

S=Path('/var/lib/household-video/coordinator-v1')

def main(backend='pumped-piglet-vm105/cuda'):
    cfg=json.loads((S/'provider-config.json').read_bytes());release=cfg['dispatch_release']
    if backend not in cfg['backends'] or backend in cfg.get('disabled_backends',[]):raise ValueError('cache_backend_disabled_or_unknown')
    for name,pin in release['files'].items():
        if hashlib.sha256((Path(release['path'])/name).read_bytes()).hexdigest()!=pin:raise ValueError('release_changed')
    sys.path.insert(0,release['path'])
    from photo_geometry.chunk_owner_client import Owner
    from photo_geometry.remote_transport import Transport,Target
    from photo_geometry.local_transport import configure
    configure(Transport,Target)
    from photo_geometry import chunk_cache,chunk_cache_rpc
    repaired=[]
    for path in (Path(cfg['root'])/'operations').glob('*/operation.json'):
        state=json.loads(path.read_bytes());op=state['operation'];control=path.parent/'cache-control'
        if op.get('operation')!='cache' or op.get('runtime',{}).get('backend')!=backend:continue
        if not (control/'state.json').exists():continue
        if json.loads((control/'state.json').read_bytes())['phase']!='initialization_intent':continue
        lock=(path.parent/'fleet-control/child-owner.lock').open('r+b')
        try:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:continue
            latest=json.loads(path.read_bytes())['invocations'][-1]
            exit_path=path.parent/'fleet-control/children'/latest['id']/'exit.json'
            if not exit_path.exists():continue
            proof=json.loads(exit_path.read_bytes());pid=proof['process']['pid']
            if proof['invocation']!=latest['id'] or pid<=0:raise ValueError('local_exit_identity')
            groups={int(n) for n in subprocess.check_output(['ps','-axo','pgid='],text=True).split()}
            if pid in groups:continue
            with chunk_cache._owned(control):
                cache=chunk_cache._read(control/'state.json');identity=cache['identity']
                if cache['phase']!='initialization_intent':continue
                transport=Transport(Target(op['runtime']['target']),Path(op['inventory']),run_id=op['run_id'])
                plan=op['enrollment']['plan']
                expected=chunk_cache._identity(transport,op['runtime']['backend'],{k:plan[k] for k in ('asset','source_version')},plan['source_sha256'],plan['source_bytes'])
                if identity!=expected:raise ValueError('cache_operation_identity_changed')
                owner=Owner(op['owner'])
                try:
                    def authority(context):
                        fresh=owner.source_authority(op['enrollment'])
                        return {'context_sha256':chunk_cache.resident.digest(context),'deadline':fresh['deadline']}
                    artifact=lambda action,packet:chunk_cache_rpc.artifact(transport,op['cache_rpc'],action,packet)
                    observed=chunk_cache._rpc(artifact,'inspect',identity,authority)
                    if observed['initialized']:continue
                    cleanup=chunk_cache._writer(lambda t,i,s:chunk_cache_rpc.writer_proof(t,i,s,local_reaped=True),transport,identity,cache)
                    chunk_cache._guard(authority,identity)
                    transport.initialize()
                    chunk_cache._guard(authority,identity)
                    if not chunk_cache._rpc(artifact,'inspect',identity,authority)['initialized']:raise ValueError('initialization_unconfirmed')
                    repaired.append({'operation':path.parent.name,'run_id':op['run_id'],'observed':time.time(),'prior_exit_sha256':hashlib.sha256(exit_path.read_bytes()).hexdigest(),'cleanup':cleanup})
                finally:
                    closed=owner.close()
                    if closed.get('all_reaped') is not True:raise ValueError('metadata_cleanup_unknown')
        finally:lock.close()
    receipt={'observed':time.time(),'backend':backend,'initialized':repaired,'model_launches':0,'claim_changes':0}
    (S/'relocation'/('cache-initialization-'+backend.replace('/','-')+'-'+str(time.time_ns())+'.json')).write_text(json.dumps(receipt,sort_keys=True))
    print(json.dumps({'initialized':len(repaired),'model_launches':0,'claim_changes':0}))

if __name__=='__main__':main(sys.argv[1] if len(sys.argv)>1 else 'pumped-piglet-vm105/cuda')
