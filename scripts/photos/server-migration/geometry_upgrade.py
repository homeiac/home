"""Select the qualified decoder and retire only proven failed geometry attempts."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

BACKEND='pumped-piglet-vm105/cuda'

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

def validate_failure(unit,log,proof):
    if unit.get('ActiveState')!='failed' or unit.get('Result')!='exit-code' or unit.get('ExecMainStatus')!='1':raise ValueError('not_application_failure')
    if not geometry_failure(log):raise ValueError('not_geometry_failure')
    cleanup=proof.get('cleanup',{})
    if proof.get('compute_reaped') is not True or cleanup.get('native_proof',{}).get('return_absent') is not True:raise ValueError('positive_cleanup_or_absence_missing')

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

def warm_metadata(owner,parent,request,retry_seconds,sleep=time.sleep):
    """Wait for native fresh metadata before interrupting the controller."""
    while True:
        try:
            return owner.observation_authority(parent['enrollment'],request)
        except Exception as error:
            if type(error).__name__!='NativeUnavailable' or str(error)!='fresh_metadata_unavailable:reaped':raise
            print(json.dumps({'state':'waiting_for_native_metadata','asset':parent['enrollment']['parent_claim']['asset'],'error':str(error)}),flush=True)
            sleep(retry_seconds)

def main(release,asset=None):
    s=Path('/var/lib/household-video/coordinator-v1');path=s/'provider-config.json'
    old=json.loads((release/'before-config.json').read_bytes());new=json.loads((release/'prepared-config.json').read_bytes());q=json.loads((release/'qualified.json').read_bytes())
    backend=q.get('backend',BACKEND)
    validate_delta(old,new,q['geometry_sha256'],backend)
    current=json.loads(path.read_bytes())
    effective=release/'effective-configs.json'
    if effective.exists():
        saved=json.loads(effective.read_bytes());old,new=saved['old'],saved['new']
        old,new=rebase_backend(current,old,new,backend)
    else:
        # Other backend upgrades can finish after this candidate was prepared.
        # Preserve their selections; require this backend and all policy unchanged.
        if current['backends'][backend]!=old['backends'][backend]:raise ValueError('backend_selection_changed')
        if {k:v for k,v in current.items() if k!='backends'}!={k:v for k,v in old.items() if k!='backends'}:raise ValueError('policy_or_owner_changed')
        prepared=new['backends'][backend];old=current;new=json.loads(json.dumps(current));new['backends'][backend]=prepared
    if backend in current.get('disabled_backends',[]):raise ValueError('backend_disabled')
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
        if not effective.exists():save(effective,{'old':old,'new':new})
        journal=Path(current['root'])/'schedule/scheduler.json'
        state=json.loads(journal.read_bytes())
        if current==old and state['binding']==binding(new):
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
                if unit.get('ActiveState')!='failed' or unit.get('Result')!='exit-code' or unit.get('ExecMainStatus')!='1':raise ValueError('not_application_failure')
                _,log=t.execute(['journalctl','--no-pager','-n','50','-o','cat','-u','evidence-job-'+opid])
                log=log.decode() if isinstance(log,bytes) else log
                if not geometry_failure(log):raise ValueError('not_geometry_failure')
                proof=chunk_reconcile.observe(t,request,child['request_sha256'],launch_intent=True,local_reaped=True,authority=lambda:provider.owner.observation_authority(parent['enrollment'],request))
                cleanup=proof.get('cleanup',{})
                validate_failure(unit,log,proof)
                receipt={'observed':time.time(),'operation_id':opid,'request_sha256':child['request_sha256'],'failure_log_sha256':hashlib.sha256(log.encode()).hexdigest(),'cleanup':cleanup,'qualified_geometry':q}
                save(release/(opid+'-proof.json'),receipt)
                # Exact owner CAS is replayable across a lost response. No direct SQL edits.
                retired=provider.owner('recover',{'request':request,'cleanup':cleanup})
                if retired.get('state') not in ('released','already_released') or retired.get('whole_source_credit')!=0:raise ValueError('recovery_not_released')
                child.update(state='released',compute_reaped=True,cleanup=cleanup,geometry_upgrade={'receipt':str(release/(opid+'-proof.json')),'native_receipt':retired})
                provider.scheduler._save()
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

if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else None)
