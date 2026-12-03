"""Reconcile failed migrated requests; retain results and never signal models."""
import argparse
from contextlib import closing
import fcntl
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time

BACKEND='chief-horse-host/cpu'
BACKENDS=(BACKEND,'fun-bedbug-ct112/cpu','pve-vm107/cpu','still-fawn-vm108/cpu')
PROBE=r'''import fcntl,hashlib,json,os,pathlib,subprocess,sys,time
p=json.loads(sys.argv[1]);root=pathlib.Path('/var/tmp/evidence-job-'+p['run_id'])
if root.resolve()!=root or (root/'.owner').read_text()!=p['run_id']:raise ValueError('remote_owner')
if hashlib.sha256((root/'package/job/request.json').read_bytes()).hexdigest()!=p['request_sha256']:raise ValueError('remote_request')
phase=json.loads((root/'runtime-phase.json').read_bytes())
if phase.get('phase')!='actual_video_exited' or type(phase.get('exit')) is not int or phase['exit']==0:raise ValueError('not_failed_runtime')
if (root/'package/job/return.json').exists():raise ValueError('retained_return_requires_collection')
unit='evidence-job-'+p['run_id']+'.service'
raw=subprocess.check_output(['systemctl','show',unit,'-p','Id','-p','Description','-p','LoadState','-p','MainPID','-p','ActiveState','-p','ControlGroup','-p','Result','-p','ExecMainStatus'],text=True)
state=dict(line.split('=',1) for line in raw.splitlines())
if state.get('Id')!=unit or state.get('MainPID')!='0' or state.get('ActiveState') not in ('failed','inactive'):raise ValueError('remote_unit_not_drained')
if state.get('LoadState')!='not-found' and state.get('Description')!=unit.removesuffix('.service'):raise ValueError('remote_unit_owner')
ancestors=set();pid=os.getpid()
while pid>1 and pid not in ancestors:
 ancestors.add(pid);pid=int((pathlib.Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()[1])
remaining=[]
for proc in pathlib.Path('/proc').iterdir():
 if not proc.name.isdigit() or int(proc.name) in ancestors:continue
 try:
  if p['run_id'].encode() in (proc/'cmdline').read_bytes() or unit in (proc/'cgroup').read_text():remaining.append(int(proc.name))
 except (FileNotFoundError,ProcessLookupError):pass
if remaining:raise ValueError('remote_helpers_remain')
locks=[]
try:
 for path in (root/'.relay.lock',root/'package/job/.source.original.lock'):
  if path.exists():
   if path.resolve()!=path:raise ValueError('remote_lock_scope')
   fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW);locks.append(fd);fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
 print(json.dumps({'observed':time.time(),'run_id':p['run_id'],'request_sha256':p['request_sha256'],'unit':state,'runtime':phase,'return_absent':True,'all_reaped':True,'remaining_pids':[]}))
finally:
 for fd in locks:os.close(fd)
'''

def validate_identity(request, identity, pin, backend):
    """Bind a supported selected target to the immutable migrated request."""
    run=identity['run_id']
    if backend not in BACKENDS or request.get('schema')!='household-temporal-remote-v1' or request.get('backend')!=backend:
        raise ValueError('legacy_backend_scope')
    if len(run)!=32 or any(c not in '0123456789abcdef' for c in run):raise ValueError('legacy_run_id')
    if (identity.get('request_sha256')!=pin or identity.get('root')!='/var/tmp/evidence-job-'+run
        or identity.get('unit')!='evidence-job-'+run):raise ValueError('legacy_identity_binding')

def validate_binding(request,identity,failure,pin):
    """Validate the older full historical failure receipt when available."""
    validate_identity(request,identity,pin,BACKEND)
    run=identity['run_id']
    for record in (failure,):
        if (record.get('request_sha256')!=pin or record.get('run_id')!=run or
            record.get('root')!='/var/tmp/evidence-job-'+run or record.get('unit')!='evidence-job-'+run):
            raise ValueError('legacy_identity_binding')
    phase=failure['runtime_phase']
    after=failure['after']
    if (phase.get('phase')!='actual_video_exited' or type(phase.get('exit')) is not int or phase['exit']==0
        or failure.get('return_collected') is not False or after.get('MainPID')!='0'
        or after.get('ActiveState') not in ('failed','inactive')):
        raise ValueError('legacy_positive_failure_required')

def validate_current_failure(cleanup, identity, pin):
    """A fresh remote probe must prove failed exit, no result and no writer."""
    phase=cleanup.get('runtime',{})
    if (cleanup.get('run_id')!=identity['run_id'] or cleanup.get('request_sha256')!=pin
        or cleanup.get('all_reaped') is not True or cleanup.get('remaining_pids')!=[]
        or cleanup.get('return_absent') is not True or phase.get('phase')!='actual_video_exited'
        or type(phase.get('exit')) is not int or phase['exit']==0):
        raise ValueError('legacy_current_failure_required')

def release_exact(db,claim,cleanup):
    """Caller holds the native short transaction; replacement and siblings fence."""
    if cleanup.get('all_reaped') is not True or cleanup.get('remaining_pids')!=[] or cleanup.get('return_absent') is not True:
        raise ValueError('legacy_cleanup_required')
    attempt=db.execute('SELECT state,cleanup_json FROM temporal_attempts WHERE attempt=?',(claim['attempt'],)).fetchone()
    if attempt and attempt[0]=='released':return False
    expected=tuple(claim[k] for k in ('asset','attempt','generation','source_version','deadline'))+('active',)
    rows=db.execute('SELECT asset,attempt,generation,source_version,deadline,state FROM temporal_claims WHERE attempt=?',(claim['attempt'],)).fetchall()
    if rows!=[expected] or attempt!=('active',None):raise ValueError('legacy_claim_changed_or_shared')
    if db.execute('SELECT state,source_version FROM jobs WHERE asset=?',(claim['asset'],)).fetchone()!=('running',claim['source_version']):raise ValueError('legacy_job_changed')
    if db.execute('SELECT 1 FROM temporal_index_outbox WHERE asset=? LIMIT 1',(claim['asset'],)).fetchone():raise ValueError('legacy_accepted_work_exists')
    db.execute("UPDATE temporal_attempts SET state='released',cleanup_json=? WHERE attempt=?",(json.dumps(cleanup,sort_keys=True),claim['attempt']))
    db.execute("UPDATE temporal_claims SET state='released' WHERE asset=? AND attempt=?",(claim['asset'],claim['attempt']))
    db.execute("UPDATE jobs SET state='pending' WHERE asset=?",(claim['asset'],))
    return True

def main(apply=False):
    s=Path('/var/lib/household-video/coordinator-v1');cfg_raw=(s/'provider-config.json').read_bytes();cfg=json.loads(cfg_raw)
    migration_raw=(s/'migration.json').read_bytes();migration=json.loads(migration_raw)
    if json.loads((s/'ACTIVE').read_bytes())['migration_sha256']!=hashlib.sha256(migration_raw).hexdigest() or migration.get('old_writers_reaped') is not True:
        raise ValueError('legacy_controller_migration_fence')
    sys.path.insert(0,cfg['dispatch_release']['path'])
    from photo_geometry.chunk_owner_client import Owner
    from photo_geometry.remote_transport import Transport,Target
    from photo_geometry.local_transport import configure
    configure(Transport,Target)
    from photo_geometry.chunk_guard import save
    owner=Owner(cfg['owner']);q=owner.context['queue'];root=q.path.parent
    folder=s/'relocation/legacy-claim-recovery';folder.mkdir(parents=True,exist_ok=True)
    results=[]
    try:
        with (folder/'owner.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with closing(sqlite3.connect(q.path.as_uri()+'?mode=ro',uri=True)) as db:
                active={r[0] for r in db.execute("SELECT attempt FROM temporal_claims WHERE state='active'")}
            for base_name in migration['legacy_returns']:
                base=Path(base_name)
                if base.resolve()!=base or not base.is_relative_to(root/'remote-dispatch'):raise ValueError('legacy_base_scope')
                request_path=base/'package/job/request.json'
                if not request_path.exists():continue
                request_raw=request_path.read_bytes();request=json.loads(request_raw);claim=request.get('claim',{})
                backend=request.get('backend')
                if backend not in BACKENDS or claim.get('attempt') not in active:continue
                row={'asset':claim['asset'],'attempt':claim['attempt'],'backend':backend,'base':str(base),'applied':False}
                try:
                    if backend=='still-fawn-vm108/cpu':
                        # Retired execution backend: observation-only approved VM route.
                        # Never enable new jobs here; release requires the same fresh failure proof.
                        runtime={'target':Target.STILL_FAWN.value}
                    else:
                        runtime_ref=cfg['backends'][backend]['runtime'];raw=Path(runtime_ref['path']).read_bytes()
                        if hashlib.sha256(raw).hexdigest()!=runtime_ref['sha256']:raise ValueError('selected_runtime_pin')
                        runtime=json.loads(raw)
                    identity=json.loads((base/'fleet-control/identity.json').read_bytes())
                    pin=hashlib.sha256(request_raw).hexdigest();validate_identity(request,identity,pin,backend)
                    if (base/'returned/return.json').exists():raise ValueError('local_return_requires_acceptance')
                    owner.context['policy_check']()
                    if owner.context['current_version'](claim['asset'])!=claim['source_version']:raise ValueError('legacy_source_changed')
                    t=Transport(Target(runtime['target']),Path(cfg['inventory']),run_id=identity['run_id'])
                    _,output=t.execute(['/usr/bin/python3','-c',PROBE,json.dumps({'run_id':identity['run_id'],'request_sha256':pin})],timeout=20)
                    cleanup=json.loads(output);validate_current_failure(cleanup,identity,pin)
                    cleanup.update(base=str(base),claim=claim,migration_sha256=hashlib.sha256(migration_raw).hexdigest())
                    proof=folder/(claim['attempt']+'-'+str(time.time_ns())+'.json');save(proof,cleanup);row['proof']=str(proof)
                    if (s/'provider-config.json').read_bytes()!=cfg_raw or request_path.read_bytes()!=request_raw:raise ValueError('legacy_selection_changed')
                    if apply:
                        with q.transaction() as db:row['applied']=release_exact(db,claim,cleanup)
                    else:
                        with closing(sqlite3.connect(q.path.as_uri()+'?mode=ro',uri=True)) as db:
                            row['current_claim']=db.execute('SELECT attempt,state FROM temporal_claims WHERE asset=?',(claim['asset'],)).fetchone()
                    row['state']='verified'
                except Exception as exc:row.update(state='held',error=type(exc).__name__+':'+str(exc))
                results.append(row);save(folder/'progress.json',{'observed':time.time(),'apply':apply,'results':results})
    finally:closure=owner.close()
    result={'observed':time.time(),'apply':apply,'results':results,'metadata_cleanup':closure,'model_signals':0,'media_copy_bytes':0}
    save(folder/('result-applied.json' if apply else 'result-checked.json'),result)
    print(json.dumps({'checked':len(results),'verified':sum(r['state']=='verified' for r in results),'released':sum(r['applied'] for r in results),'held':[{k:r[k] for k in ('asset','error')} for r in results if r['state']=='held']}),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true');main(parser.parse_args().apply)
