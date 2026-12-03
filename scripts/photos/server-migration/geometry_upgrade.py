"""Select the qualified decoder and retire only proven failed geometry attempts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import re
import argparse

BACKEND='pumped-piglet-vm105/cuda'

ARCHIVED_FAILURE=r'''import hashlib,json,pathlib,subprocess,sys,uuid
run=sys.argv[1];root=pathlib.Path('/var/tmp/evidence-job-'+run)
request=root/'request.json';guard=root/'guard.json'
if request.is_symlink() or guard.is_symlink() or not 0<request.stat().st_size<=1048576 or not 0<guard.stat().st_size<=4096:raise ValueError('archived_failure_extent')
rows=subprocess.check_output(['journalctl','--no-pager','-n','100','-o','json','-u','evidence-job-'+run],text=True,timeout=10)
print(json.dumps({'current_boot_id':uuid.UUID(pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()).hex,
 'request_sha256':hashlib.sha256(request.read_bytes()).hexdigest(),'guard':json.loads(guard.read_bytes()),
 'records':[{'boot':r.get('_BOOT_ID'),'invocation':r.get('_SYSTEMD_INVOCATION_ID'),'message':r.get('MESSAGE','')}
  for line in rows.splitlines() if (r:=json.loads(line))]}))'''

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()

def binding(config):
    return digest({'backends':{name:{'execution_profile':json.loads(Path(spec['runtime']['path']).read_bytes())['execution_profile'],'session_sha256':spec['session']['sha256']} for name,spec in config['backends'].items()},'processing_contract':config['processing_contract'],'policy':config['policy']})

def validate_delta(old,new,geometry_sha,backend=BACKEND):
    """Permit one backend's qualified geometry implementation; preserve policy."""
    left=json.loads(json.dumps(old));right=json.loads(json.dumps(new))
    a=left['backends'][backend];b=right['backends'][backend]
    oldrt=json.loads(Path(a['runtime']['path']).read_bytes());newrt=json.loads(Path(b['runtime']['path']).read_bytes())
    expected=json.loads(json.dumps(oldrt['execution_profile']));expected['code_sha256']['cricket.display_geometry']=geometry_sha
    if newrt['execution_profile']!=expected:raise ValueError('profile_delta')
    a.pop('runtime');b.pop('runtime');a.pop('runtime_pins');b.pop('runtime_pins')
    if left!=right:raise ValueError('unrelated_config_change')

def geometry_failure(log):
    """Admit only the two observed aspect-ratio failures, never arbitrary exits."""
    return 'cricket/display_geometry.py' in log and any(
        'ValueError: '+reason in log.splitlines()
        for reason in ('unknown_or_non_square_pixels','unknown_sample_aspect_ratio'))

def validate_archived_failure(unit,archive,expected,guard):
    """Admit an exact journaled failure across reboot, never mere unit absence."""
    if not isinstance(expected,str) or not re.fullmatch('[0-9a-f]{64}',expected):raise ValueError('archived_request_digest_required')
    if not (unit.get('LoadState')=='not-found' and unit.get('ActiveState')=='inactive'
            and unit.get('MainPID')=='0' and unit.get('ControlGroup')==''):
        raise ValueError('not_rebooted_terminal_unit')
    if not archive or archive.get('request_sha256')!=expected or archive.get('guard')!=guard:
        raise ValueError('archived_request_or_guard_changed')
    if (guard.get('request_sha256')!=expected or guard.get('child_waited') is not True
            or type(guard.get('exit')) is not int or guard.get('exit')!=1 or guard.get('reason') is not None):
        raise ValueError('archived_application_exit_missing')
    records=archive['records'];boots={r['boot'] for r in records}
    current=archive.get('current_boot_id','')
    if (len(boots)!=1 or not re.fullmatch('[0-9a-f]{32}',current)
            or any(not isinstance(b,str) or not re.fullmatch('[0-9a-f]{32}',b) or b==current for b in boots)):
        raise ValueError('archived_boot_not_distinct')
    errors=[i for i,r in enumerate(records) if r['message'] in (
        'ValueError: unknown_or_non_square_pixels','ValueError: unknown_sample_aspect_ratio')]
    if not errors:raise ValueError('archived_geometry_failure_missing')
    index=errors[-1];invocation=records[index]['invocation']
    if not invocation or not any('cricket/display_geometry.py' in r['message'] and r['invocation']==invocation for r in records[:index]):
        raise ValueError('archived_geometry_invocation_missing')
    later=[r['message'] for r in records[index+1:]]
    if any(m.startswith('Started ') for m in later):raise ValueError('archived_later_invocation')
    exits=[i for i,m in enumerate(later) if 'Main process exited, code=exited, status=1/FAILURE' in m]
    if not exits or not any("Failed with result 'exit-code'." in m for m in later[exits[-1]+1:]):
        raise ValueError('archived_systemd_exit_missing')

def validate_failure(unit,log,proof,archive=None,expected=None):
    if not geometry_failure(log):raise ValueError('not_geometry_failure')
    cleanup=proof.get('cleanup',{})
    if proof.get('compute_reaped') is not True or cleanup.get('native_proof',{}).get('return_absent') is not True:raise ValueError('positive_cleanup_or_absence_missing')
    if 'unit' in cleanup and cleanup['unit']!=unit:raise ValueError('failure_unit_changed')
    if unit.get('ActiveState')!='failed' or unit.get('Result')!='exit-code' or unit.get('ExecMainStatus')!='1':
        if archive is None:raise ValueError('not_application_failure')
        validate_archived_failure(unit,archive,expected,cleanup['native_proof'].get('guard',{}))

def selected_parent(parent,asset):
    """A first-video qualification releases only that exact source enrollment."""
    return asset is None or parent.get('enrollment',{}).get('parent_claim',{}).get('asset')==asset

def recovery_candidates(state,backend,asset,old_profile):
    """Find outstanding exact-profile claims, including after prior selection."""
    return [(parent,child) for parent in state['parents'] if selected_parent(parent,asset)
            for child in parent['children'] if child['backend']==backend
            and child['state'] not in ('released','no_interval','retained_native')
            and not child.get('accepted') and child.get('request',{}).get('execution_profile')==old_profile]

def rebase_backend(current,old,new,backend):
    """Preserve other backends' later selections when retrying this upgrade."""
    if current['backends'][backend] not in (old['backends'][backend],new['backends'][backend]):
        raise ValueError('backend_selection_changed')
    if {k:v for k,v in current.items() if k!='backends'}!={k:v for k,v in old.items() if k!='backends'}:
        raise ValueError('policy_or_owner_changed')
    before=json.loads(json.dumps(current));after=json.loads(json.dumps(current))
    before['backends'][backend]=old['backends'][backend]
    after['backends'][backend]=new['backends'][backend]
    return before,after

def validate_replacement(config,qualification,release,disabled):
    """Recovery cannot enable a disabled backend or invent a replacement profile."""
    replacement=qualification['backend']
    if (disabled not in config['backends'] or replacement not in config['backends']
            or disabled not in config.get('disabled_backends',[]) or replacement in config.get('disabled_backends',[]) or replacement==disabled):
        raise ValueError('disabled_recovery_scope')
    if qualification.get('tests_passed')!=6:raise ValueError('replacement_not_qualified')
    reference=config['backends'][replacement]['runtime'];path=Path(reference['path']);raw=path.read_bytes()
    if path!=release/'runtime.json' or hashlib.sha256(raw).hexdigest()!=reference['sha256']:
        raise ValueError('replacement_not_selected')
    profile=json.loads(raw)['execution_profile']
    if profile['code_sha256']['cricket.display_geometry']!=qualification['geometry_sha256']:
        raise ValueError('replacement_geometry_changed')

def warm_metadata(owner,parent,request,retry_seconds,sleep=time.sleep):
    """Wait for native fresh metadata before interrupting the controller."""
    while True:
        try:
            return owner.observation_authority(parent['enrollment'],request)
        except Exception as error:
            if type(error).__name__!='NativeUnavailable' or str(error)!='fresh_metadata_unavailable:reaped':raise
            print(json.dumps({'state':'waiting_for_native_metadata','asset':parent['enrollment']['parent_claim']['asset'],'error':str(error)}),flush=True)
            sleep(retry_seconds)

def main(release,asset=None,disabled_backend=None):
    s=Path('/var/lib/household-video/coordinator-v1');path=s/'provider-config.json'
    current=json.loads(path.read_bytes())
    q=json.loads((release/'qualified.json').read_bytes())
    if disabled_backend:
        validate_replacement(current,q,release,disabled_backend)
        backend=disabled_backend;old=json.loads(json.dumps(current));new=json.loads(json.dumps(current))
        release=release/'disabled-recovery'/backend.replace('/','-');release.mkdir(parents=True,exist_ok=True)
    else:
        old=json.loads((release/'before-config.json').read_bytes());new=json.loads((release/'prepared-config.json').read_bytes())
        backend=q.get('backend',BACKEND)
        validate_delta(old,new,q['geometry_sha256'],backend)
    effective=release/'effective-configs.json'
    if disabled_backend:pass
    elif effective.exists():
        saved=json.loads(effective.read_bytes());old,new=saved['old'],saved['new']
        old,new=rebase_backend(current,old,new,backend)
    else:
        # Other backend upgrades can finish after this candidate was prepared.
        # Preserve their selections; require this backend and all policy unchanged.
        if current['backends'][backend]!=old['backends'][backend]:raise ValueError('backend_selection_changed')
        if {k:v for k,v in current.items() if k!='backends'}!={k:v for k,v in old.items() if k!='backends'}:raise ValueError('policy_or_owner_changed')
        prepared=new['backends'][backend];old=current;new=json.loads(json.dumps(current));new['backends'][backend]=prepared
    if backend in current.get('disabled_backends',[]) and not disabled_backend:raise ValueError('backend_disabled')
    if current not in (old,new):raise ValueError('selected_configuration_changed')
    old_profile=json.loads(Path(old['backends'][backend]['runtime']['path']).read_bytes())['execution_profile']
    snapshot=json.loads((Path(current['root'])/'schedule/scheduler.json').read_bytes())
    candidates=recovery_candidates(snapshot,backend,asset,old_profile)
    if current==new and not candidates:
        print(json.dumps({'state':'already_selected_no_failed_profile_claims','backend':backend,'asset':asset}),flush=True)
        return
    sys.path.insert(0,current['dispatch_release']['path'])
    from photo_geometry.chunk_guard import save
    from photo_geometry import chunk_native_provider as native,chunk_reconcile
    from photo_geometry.local_transport import configure
    from photo_geometry.remote_transport import Transport,Target
    configure(Transport,Target)
    # Reuse the selected controller's Linux process-group predicate.
    import importlib.util
    execstart=subprocess.check_output(['systemctl','show','household-video-chunks','-p','ExecStart','--value'],text=True)
    import re
    entry=re.search(r'(/var/lib/household-video/coordinator-v1/controller-releases/[a-f0-9]+/controller.py)',execstart).group(1)
    spec=importlib.util.spec_from_file_location('selected_controller',entry);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    native.group_absent=module.linux_group_absent
    migration_raw=(s/'migration.json').read_bytes()
    if json.loads((s/'ACTIVE').read_bytes())['migration_sha256']!=hashlib.sha256(migration_raw).hexdigest():raise ValueError('migration_activation_pin')
    migration=json.loads(migration_raw)
    props=subprocess.check_output(['systemctl','show','household-video-chunks','-p','KillMode','-p','TimeoutStopUSec'],text=True)
    if 'KillMode=process' not in props or 'TimeoutStopUSec=infinity' not in props:raise ValueError('controller_stop_contract')
    warm_owner=None
    if asset is not None:
        if not candidates:raise ValueError('no_matching_old_profile_claim')
        parent,child=candidates[0];request=child['request']
        warm_owner=native.Owner(current['owner'])
        try:warm_metadata(warm_owner,parent,request,current['policy']['retry_seconds'])
        except BaseException:
            warm_owner.close();raise
    subprocess.run(['systemctl','stop','household-video-chunks'],check=True)
    provider=None
    try:
        if json.loads(path.read_bytes())!=current:raise ValueError('configuration_raced')
        if not disabled_backend and not effective.exists():save(effective,{'old':old,'new':new})
        journal=Path(current['root'])/'schedule/scheduler.json'
        state=json.loads(journal.read_bytes())
        if not disabled_backend and current==old and state['binding']==binding(new):
            import fcntl
            with (journal.parent/'scheduler.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                intent=json.loads((release/'selection-intent.json').read_bytes())
                if intent['new_binding']!=binding(new) or intent['old_binding']!=binding(old) or intent['selected_state_sha256']!=digest(state):raise ValueError('selection_replay_changed')
                save(path,new);current=new
        provider=native.Provider(current,{})
        if warm_owner is not None:
            provider.owner.close()
            provider.owner=warm_owner
            provider.scheduler.close_callback=warm_owner.close
            warm_owner=None
        state=provider.scheduler.state
        if not (release/'schedule-before.json').exists():save(release/'schedule-before.json',state)
        for parent in state['parents']:
            if not selected_parent(parent,asset):continue
            for child in parent['children']:
                if child['backend']!=backend or child['state'] in ('released','no_interval','retained_native') or child.get('accepted'):continue
                if child.get('request',{}).get('execution_profile')!=old_profile:continue
                if child.get('return_reference'):raise ValueError('retained_return_requires_acceptance')
                request=child['request'];opid=child['operation_id']
                # Only original-profile application failures qualify for this migration.
                if request['execution_profile']!=json.loads(Path(old['backends'][backend]['runtime']['path']).read_bytes())['execution_profile']:raise ValueError('child_profile_changed')
                result=module.migrated_operation(migration,'chunk:'+opid,{},start=False)
                if result is None:result=provider.operation('chunk:'+opid,{},start=False)
                if result['state']!='reaped_failed':raise ValueError('local_controller_not_reaped')
                rt=json.loads(Path(old['backends'][backend]['runtime']['path']).read_bytes())
                t=Transport(Target(rt['target']),Path(current['inventory']),run_id=opid)
                unit=t.status()
                _,log=t.execute(['journalctl','--no-pager','-n','50','-o','cat','-u','evidence-job-'+opid])
                log=log.decode() if isinstance(log,bytes) else log
                if not geometry_failure(log):raise ValueError('not_geometry_failure')
                archive=None
                if unit.get('LoadState')=='not-found':
                    _,raw=t.execute(['/usr/bin/python3','-c',ARCHIVED_FAILURE,opid],timeout=20)
                    archive=json.loads(raw)
                proof=chunk_reconcile.observe(t,request,child['request_sha256'],launch_intent=True,local_reaped=True,authority=lambda:provider.owner.observation_authority(parent['enrollment'],request))
                cleanup=proof.get('cleanup',{})
                validate_failure(unit,log,proof,archive,child['request_sha256'])
                receipt={'observed':time.time(),'operation_id':opid,'request_sha256':child['request_sha256'],'failure_log_sha256':hashlib.sha256(log.encode()).hexdigest(),'cleanup':cleanup,'qualified_geometry':q,'archived_failure':archive}
                save(release/(opid+'-proof.json'),receipt)
                # Exact owner CAS is replayable across a lost response. No direct SQL edits.
                retired=provider.owner('recover',{'request':request,'cleanup':cleanup})
                if retired.get('state') not in ('released','already_released') or retired.get('whole_source_credit')!=0:raise ValueError('recovery_not_released')
                child.update(state='released',compute_reaped=True,cleanup=cleanup,geometry_upgrade={'receipt':str(release/(opid+'-proof.json')),'native_receipt':retired})
                provider.scheduler._save()
        if disabled_backend:
            if json.loads(path.read_bytes())!=current:raise ValueError('recovery_configuration_changed')
            save(release/'recovered.json',{'observed':time.time(),'disabled_backend':backend,
                'qualified_replacement':q['backend'],'config_changed':False,'accepted_chunks_preserved':True,'model_signals':0})
        else:
            state['binding']=binding(new)
            save(release/'selection-intent.json',{'old_binding':binding(old),'new_binding':binding(new),'selected_state_sha256':digest(state),'observed':time.time()})
            provider.scheduler._save();save(path,new)
            save(release/'selected.json',{'observed':time.time(),'geometry_sha256':q['geometry_sha256'],'recovery_asset':asset,'model_signals':0,'source_copy_bytes':0,'other_service_changes':0})
    finally:
        if provider is not None:provider.close()
        if warm_owner is not None:warm_owner.close()
        selected=json.loads(path.read_bytes());journal=json.loads((Path(selected['root'])/'schedule/scheduler.json').read_bytes())
        if journal['binding']==binding(selected):subprocess.run(['systemctl','start','household-video-chunks'],check=True)
    print(json.dumps({'selected':str(release),'model_signals':0}),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('release',type=Path);parser.add_argument('asset',nargs='?')
    parser.add_argument('--disabled-backend')
    args=parser.parse_args();main(args.release,args.asset,args.disabled_backend)
