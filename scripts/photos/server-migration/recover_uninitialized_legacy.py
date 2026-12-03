"""Recover exact pre-initialization failures after positive controller and VM cleanup.

Missing remote files alone never qualify. Require pinned failed child intents,
both closed cutover snapshots, a fresh old-host stop fence, the actual reset/boot
receipt, no old guest process/unit/root, fresh source authority and native CAS.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time


def validate_launch(identity, installation, status, intent, exit_record, *, request_pin, prepared_pin, intent_pin):
    """Only an exact, positively failed controller that never initialized qualifies."""
    if (identity.get('initialized') is not False or any(k in identity for k in ('launch_intent','started'))
            or installation.get('launched') is not False or installation.get('controller_kind')!='native_child'
            or installation.get('request_sha256')!=request_pin or installation.get('prepared_sha256')!=prepared_pin
            or status.get('phase')!='held' or status.get('error')!='TransportError' or status.get('detail')!='ssh_exit_255'
            or intent.get('schema')!='video-child-intent-v1' or intent.get('request_sha256')!=request_pin
            or exit_record.get('request_sha256')!=request_pin or exit_record.get('intent_sha256')!=intent_pin
            or exit_record.get('invocation')!=intent.get('invocation')
            or exit_record.get('error')!='TransportError' or type(exit_record.get('exit')) is not int or exit_record['exit']!=1
            or exit_record.get('owned_lock') is not True
            or exit_record.get('script_sha256')!=installation['files']['dispatch.py']
            or status.get('controller_pid')!=exit_record.get('process',{}).get('pid')
            or intent.get('installed')!={key:installation[key] for key in ('base','release','files')}):
        raise ValueError('exact_failed_preinitialization_required')


def bookkeeping_pins(root):
    """A preserved session descriptor is not frame/model evidence; pin it unchanged."""
    if root.is_symlink():raise ValueError('retained_evidence_symlink')
    paths=[p for p in root.rglob('*') if p.is_file() or p.is_symlink()] if root.exists() else []
    session=root/'session.json'
    if not paths:return {}
    if paths!=[session] or session.is_symlink():raise ValueError('retained_body_evidence')
    raw=session.read_bytes();value=json.loads(raw)
    if not isinstance(value,dict) or set(value)!={'output_kind','peers','requested','resources','run_id','stages','topology','version','workload'}:
        raise ValueError('unrecognized_session_bookkeeping')
    return {str(session):hashlib.sha256(raw).hexdigest()}


RESET=r'''import hashlib,json,pathlib,subprocess,time
base=pathlib.Path('/var/lib/still-fawn-video-recovery');current=json.loads(subprocess.check_output(['pvesh','get','/nodes/still-fawn/qemu/108/status/current','--output-format','json'],text=True,timeout=10))
matches=[]
for path in base.glob('reset-*/result.json'):
 raw=path.read_bytes();r=json.loads(raw);boot=path.with_name('boot-progress.json')
 if r.get('action')!='qm_reset_108' or r.get('exit')!=0 or r.get('expected_qemu_pid')!=current.get('pid') or not boot.is_file():continue
 braw=boot.read_bytes();b=json.loads(braw)
 if not b.get('guest',{}).get('boot_id'):continue
 resume=path.with_name('resume-reset-result.json')
 if r.get('after',{}).get('qmpstatus')=='prelaunch':
  if not resume.is_file():continue
  rr=json.loads(resume.read_bytes())
  if rr.get('exit')!=0 or rr.get('qmpstatus')!='running' or rr.get('additional_resets')!=0:continue
 if subprocess.check_output(['qm','config','108'],text=True,timeout=10)!=path.with_name('before-config.txt').read_text():continue
 matches.append({'observed':time.time(),'reset_observed':r['observed'],'pid':current['pid'],'boot_id':b['guest']['boot_id'],'receipt':str(path),'receipt_sha256':hashlib.sha256(raw).hexdigest(),'boot_receipt_sha256':hashlib.sha256(braw).hexdigest()})
if current.get('qmpstatus')!='running' or len(matches)!=1:raise ValueError('exact_running_reset_boot_required')
print(json.dumps(matches[0]))'''

GUEST=r'''import json,os,pathlib,subprocess,sys,time
p=json.loads(sys.argv[1]);boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if boot!=p['boot_id']:raise ValueError('guest_boot_changed')
root=pathlib.Path('/var/tmp/evidence-job-'+p['run_id'])
if os.path.lexists(root):raise ValueError('remote_root_requires_reconciliation')
unit='evidence-job-'+p['run_id']+'.service';raw=subprocess.check_output(['systemctl','show',unit,'-p','Id','-p','MainPID','-p','LoadState','-p','ActiveState','-p','ControlGroup'],text=True,timeout=5);v=dict(line.split('=',1) for line in raw.splitlines())
if v.get('Id')!=unit or v.get('MainPID')!='0' or v.get('LoadState')!='not-found' or v.get('ActiveState')!='inactive' or v.get('ControlGroup')!='':raise ValueError('old_guest_unit_not_absent')
ancestors=set();pid=os.getpid()
while pid>1 and pid not in ancestors:
 ancestors.add(pid);pid=int((pathlib.Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()[1])
for proc in pathlib.Path('/proc').iterdir():
 if not proc.name.isdigit() or int(proc.name) in ancestors:continue
 try:
  if p['run_id'].encode() in (proc/'cmdline').read_bytes() or unit in (proc/'cgroup').read_text():raise ValueError('old_guest_process_remains')
 except (FileNotFoundError,ProcessLookupError):pass
print(json.dumps({'observed':time.time(),'boot_id':boot,'run_id':p['run_id'],'root_absent':True,'unit':v,'all_reaped':True,'remaining_pids':[],'return_absent':True}))'''


def execute(apply):
    if os.uname().nodename!='pumped-piglet':raise ValueError('piglet_required')
    from recover_legacy_claims import release_exact,validate_identity
    from recover_pretransport_claim import validate_cutovers,SOURCE
    state=Path('/var/lib/household-video/coordinator-v1');cfgraw=(state/'provider-config.json').read_bytes();cfg=json.loads(cfgraw)
    migration_raw=(state/'migration.json').read_bytes();migration=json.loads(migration_raw);active_raw=(state/'ACTIVE').read_bytes()
    if json.loads(active_raw)['migration_sha256']!=hashlib.sha256(migration_raw).hexdigest():raise ValueError('migration_pin')
    closed_raw=(state/'relocation/source-closed.json').read_bytes();closed=json.loads(closed_raw)
    sys.path.insert(0,cfg['dispatch_release']['path'])
    from photo_geometry.chunk_owner_client import Owner
    from photo_geometry.remote_transport import Transport,Target
    from photo_geometry.chunk_guard import save
    owner=Owner(cfg['owner']);q=owner.context['queue'];runtime=q.path.parent
    from cricket.chunk_parent import verify_checkpoint
    folder=state/'relocation/uninitialized-legacy-recovery';folder.mkdir(mode=0o700,parents=True,exist_ok=True);rows=[]
    try:
        with (state/'relocation/legacy-claim-recovery/owner.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            pins=[]
            for path in (state/'queue-preflight-archived.sqlite3',state/'relocation/queue.sqlite3'):
                with path.open('rb') as stream:pins.append(hashlib.file_digest(stream,'sha256').hexdigest())
            host=Transport(Target.STILL_FAWN_HOST,Path(cfg['inventory']));_,raw=host.execute(['/usr/bin/python3','-c',RESET],timeout=25);reset=json.loads(raw)
            for name in migration['legacy_returns']:
                base=Path(name);identity_path=base/'fleet-control/identity.json'
                if base.resolve()!=base or not base.is_relative_to(runtime/'remote-dispatch'):raise ValueError('legacy_base_scope')
                if not identity_path.exists():continue
                identity=json.loads(identity_path.read_bytes());request_path=base/'package/job/request.json';request_raw=request_path.read_bytes();request=json.loads(request_raw)
                if request.get('backend')!='still-fawn-vm108/cpu' or identity.get('initialized') is not False:continue
                expected=request['claim'];asset=expected['asset']
                with sqlite3.connect(q.path.as_uri()+'?mode=ro',uri=True) as db:
                    db.row_factory=sqlite3.Row;current=db.execute('SELECT * FROM temporal_claims WHERE asset=?',(asset,)).fetchone()
                    if current is None or current['state']!='active' or current['attempt']!=expected['attempt']:continue
                    claim=dict(current);started=db.execute('SELECT started FROM temporal_attempts WHERE attempt=?',(claim['attempt'],)).fetchone()[0]
                    stages=[dict(r) for r in db.execute('SELECT * FROM temporal_stages WHERE asset=?',(asset,))]
                row={'asset':asset,'attempt':claim['attempt'],'applied':False}
                try:
                    pin=hashlib.sha256(request_raw).hexdigest();validate_identity(request,identity,pin,'still-fawn-vm108/cpu')
                    if any(expected[k]!=claim[k] for k in ('asset','attempt','generation','source_version','deadline')):raise ValueError('legacy_claim_changed')
                    archives=[]
                    for path in (state/'queue-preflight-archived.sqlite3',state/'relocation/queue.sqlite3'):
                        with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
                            db.row_factory=sqlite3.Row;archives.append([dict(r) for r in db.execute('SELECT * FROM temporal_claims WHERE asset=?',(asset,))])
                    validate_cutovers(claim,started,migration,closed,archives,pins)
                    files=[identity_path,request_path,base/'prepared.json',base/'fleet-control/installation.json',base/'fleet-control/status.json']
                    installation=json.loads(files[3].read_bytes());status=json.loads(files[4].read_bytes());exits=list((base/'fleet-control/children').glob('*/exit.json'))
                    if len(exits)!=1:raise ValueError('single_failed_invocation_required')
                    exit_path=exits[0];intent_path=exit_path.with_name('intent.json');intent_raw=intent_path.read_bytes();intent=json.loads(intent_raw);exit_record=json.loads(exit_path.read_bytes());files.extend([exit_path,intent_path])
                    validate_launch(identity,installation,status,intent,exit_record,request_pin=pin,prepared_pin=hashlib.sha256(files[2].read_bytes()).hexdigest(),intent_pin=hashlib.sha256(intent_raw).hexdigest())
                    if intent['intent_path']!=str(intent_path) or intent['invocation']!=exit_path.parent.name or installation['base']!=str(base) or exit_record['finished']>=reset['reset_observed']:raise ValueError('controller_reset_scope')
                    for relative,digest in installation['files'].items():
                        path=Path(installation['release'])/relative
                        if not path.resolve().is_relative_to(base) or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:raise ValueError('installed_controller_pin')
                        files.append(path)
                    saved={str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in files}
                    if any((base/'fleet-control'/name).exists() for name in ('expected.json','stream-upload.json','qualification.json','transfer-handoff.json')) or (base/'returned').exists():raise ValueError('later_transport_or_return_exists')
                    if len(stages)!=1 or stages[0]['stage']!='source' or stages[0]['source_version']!=claim['source_version']:raise ValueError('source_only_required')
                    saved.update(bookkeeping_pins(runtime/'evidence'/asset/hashlib.sha256(claim['source_version'].encode()).hexdigest()))
                    if any(json.loads(path.read_bytes()).get('asset')==asset for path in Path(owner.context['parent_root']).glob('*/intent.json')):raise ValueError('native_parent_exists')
                    stage=stages[0];source,digest=verify_checkpoint(stage['reference'],stage['digest'],asset,claim['source_version'],json.loads(claim['source_version'])[2])
                    with source.open('rb') as stream:
                        if hashlib.file_digest(stream,'sha256').hexdigest()!=digest:raise ValueError('source_content_changed')
                    owner.context['policy_check']()
                    if owner.context['current_version'](asset)!=claim['source_version']:raise ValueError('source_version_changed')
                    _,raw=host.execute(['/usr/bin/python3','-c',SOURCE,json.dumps({'boot':closed['source_boot_id'],'runtime':str(runtime),'attempt':claim['attempt']})],timeout=20);old_host=json.loads(raw)
                    _,raw=Transport(Target.STILL_FAWN,Path(cfg['inventory']),run_id=identity['run_id']).execute(['/usr/bin/python3','-c',GUEST,json.dumps({'run_id':identity['run_id'],'boot_id':reset['boot_id']})],timeout=20);cleanup=json.loads(raw)
                    cleanup.update(claim=claim,base=str(base),reset=reset,old_host=old_host,archive_sha256=pins,source_sha256=digest,local_files=saved,proof_kind='failed_controller_before_remote_initialization')
                    proof=folder/(claim['attempt']+'-'+str(time.time_ns())+'.json');save(proof,cleanup);row['proof']=str(proof)
                    if ((state/'provider-config.json').read_bytes()!=cfgraw or (state/'migration.json').read_bytes()!=migration_raw or (state/'ACTIVE').read_bytes()!=active_raw or (state/'relocation/source-closed.json').read_bytes()!=closed_raw or any(hashlib.sha256(Path(path).read_bytes()).hexdigest()!=value for path,value in saved.items())):raise ValueError('recovery_binding_changed')
                    if apply:
                        with q.transaction() as db:
                            if db.execute("SELECT 1 FROM temporal_stages WHERE asset=? AND stage!='source' LIMIT 1",(asset,)).fetchone():raise ValueError('body_stage_appeared')
                            if db.execute("SELECT 1 FROM temporal_chunk_attempts WHERE json_extract(request,'$.parent_claim.attempt')=? LIMIT 1",(claim['attempt'],)).fetchone():raise ValueError('native_child_request_exists')
                            row['applied']=release_exact(db,claim,cleanup)
                    row['state']='verified'
                except Exception as error:row.update(state='held',error=type(error).__name__+':'+str(error))
                rows.append(row);save(folder/'progress.json',{'observed':time.time(),'apply':apply,'rows':rows})
    finally:closure=owner.close()
    value={'observed':time.time(),'apply':apply,'rows':rows,'metadata_cleanup':closure,'model_signals':0};save(folder/('applied.json' if apply else 'checked.json'),value)
    print(json.dumps({'checked':len(rows),'verified':sum(r['state']=='verified' for r in rows),'released':sum(r['applied'] for r in rows),'held':[r for r in rows if r['state']=='held']}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true');parser.add_argument('--on-host',action='store_true');args=parser.parse_args()
    if args.on_host:execute(args.apply)
    else:
        from start_handoff import INSTALL,remote
        here=Path(__file__).parent;files={name:(here/name).read_text() for name in ('recover_uninitialized_legacy.py','recover_pretransport_claim.py','recover_legacy_claims.py')};pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest();installed=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':files})
        launch=r'''import json,shlex,subprocess,sys
p=json.load(sys.stdin);unit='household-video-preinit-'+p['pin'][:12]+('-apply' if p['apply'] else '-check');environment=subprocess.check_output(['systemctl','show','household-video-index.service','-p','Environment','--value'],text=True);paths=next(v for v in shlex.split(environment) if v.startswith('PYTHONPATH='))
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=TimeoutStopSec=infinity','/usr/bin/env',paths,'/usr/bin/python3',p['script'],'--on-host',*(['--apply'] if p['apply'] else [])],check=True);print(json.dumps({'unit':unit,'apply':p['apply'],'mac_required':False}))'''
        print(json.dumps(remote('pumped-piglet',launch,{'pin':pin,'script':installed['recover_uninitialized_legacy.py'],'apply':args.apply})))
