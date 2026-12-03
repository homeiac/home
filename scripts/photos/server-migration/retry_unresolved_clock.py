"""Resume one positively failed enrollment through native APIs with a verified clock.

The existing source, claim, generation, owner code and worker profiles are kept.
Only a zero-duration stream whose complete generated PTS matches native sampling
can use this scoped planner callback. No SQL claim writes or model signals.
"""
import argparse
from fractions import Fraction
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time


def validate(qualification, intent, record):
    """Reject guessed clocks, a different source, partial samples or started work."""
    clock=qualification['candidate_clock'];header=qualification['metadata_clock']
    if (qualification.get('native_sampling_equivalent') is not True
            or not qualification.get('comparisons')
            or any(row.get('matches') is not True or row.get('exit')!=0
                   or row.get('actual_times')!=row.get('expected_times')
                   or not row.get('actual_times') for row in qualification['comparisons'])
            or header.get('duration_ts')!=0
            or clock.get('basis')!='ffprobe_genpts_complete_decode_to_eof'
            or clock.get('decoded_frames',0)<=0
            or Fraction(clock['time_base'])<=0 or Fraction(clock['duration'])<=0
            or clock['origin_pts']!=header['start_pts']
            or Fraction(clock['time_base'])!=Fraction(header['time_base'])
            or Fraction(clock['duration'])!=(clock['end_pts_exclusive']-clock['origin_pts'])*Fraction(clock['time_base'])):
        raise ValueError('complete_equivalent_clock_required')
    if (qualification['asset']!=intent['asset']
            or qualification['source_version']!=intent['source_version']
            or record['enrollment_id']!=intent['enrollment_id']
            or record.get('state')!='enrolling' or record.get('children')
            or record.get('enrollment') is not None
            or record.get('hold') is not True
            or record.get('error')!='ValueError:native_operation_held:ValueError:Unresolved video stream extent'):
        raise ValueError('exact_unstarted_failed_enrollment_required')
    edge=Fraction(0)
    for row in qualification['comparisons']:
        start,end=map(Fraction,row['interval'])
        if start!=edge or end<=start or end-start>15:raise ValueError('complete_clock_interval_coverage_required')
        edge=end
    if edge!=Fraction(clock['duration']):raise ValueError('complete_clock_interval_coverage_required')


def execute(enrollment):
    """Run on Piglet in a dedicated systemd-owned source process group."""
    if os.uname().nodename!='pumped-piglet':raise ValueError('piglet_required')
    state=Path('/var/lib/household-video/coordinator-v1');cfgpath=state/'provider-config.json';cfgraw=cfgpath.read_bytes();cfg=json.loads(cfgraw)
    mac=state/'mac-slave';macraw=(mac/'config.json').read_bytes();mcfg=json.loads(macraw)
    if mcfg['owner']!=cfg['owner']:raise ValueError('native_owner_changed')
    sys.path.insert(0,cfg['dispatch_release']['path'])
    from photo_geometry.chunk_owner_client import Owner
    from photo_geometry.chunk_guard import save
    owner=Owner(cfg['owner']);provider=None;stopped=False
    root=state/'source-clock-repairs'/enrollment;root.mkdir(parents=True,mode=0o700,exist_ok=True)
    try:
        parent=Path(owner.context['parent_root'])/enrollment;intent=json.loads((parent/'intent.json').read_bytes())
        journal=Path(mcfg['root'])/'schedule/scheduler.json'
        record=next(row for row in json.loads(journal.read_bytes())['parents'] if row['enrollment_id']==enrollment)
        from qualify_source_clock import READ
        result=subprocess.run([sys.executable,'-c',READ],input=json.dumps({'asset':intent['asset']}),text=True,capture_output=True,timeout=90)
        if result.returncode:raise RuntimeError(result.stderr[-2000:])
        qualification=json.loads(result.stdout);validate(qualification,intent,record)
        with owner.context['queue'].transaction() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='temporal_chunk_attempts'").fetchone():
                # Native requests record the exact parent; never repair over body work.
                if any(json.loads(row[0])['parent_claim']['attempt']==intent['attempt'] for row in db.execute('SELECT request FROM temporal_chunk_attempts')):
                    raise ValueError('existing_native_body_work')
        # A prior qualification is committed before native enrollment. It is the
        # replay fence if the process dies after the native plan is committed.
        prior=root/'qualification.json'
        if (parent/'enrolled.json').exists() or (parent/'plan.json').exists():
            if not prior.exists():raise ValueError('native_plan_without_prior_clock_proof')
            old=json.loads(prior.read_bytes())
            if any(old[k]!=qualification[k] for k in ('asset','source_version','source_sha256','candidate_clock','ffprobe_sha256','ffmpeg_sha256')):
                raise ValueError('clock_qualification_changed')
        else:save(prior,qualification)
        scope=cfg['source_scope']
        for key in ('source_process_identity','source_invocation'):
            ref=scope[key];raw=Path(ref['path']).read_bytes()
            if hashlib.sha256(raw).hexdigest()!=ref['sha256']:raise ValueError('source_scope_pin')
            sys.path.insert(0,str(Path(ref['path']).parent))
        from source_invocation import registered
        from cricket.chunk_parent import verify_checkpoint
        source,digest=verify_checkpoint(intent['source_reference'],intent['source_receipt_sha256'],intent['asset'],intent['source_version'],intent['source_bytes'])
        if digest!=qualification['source_sha256']:raise ValueError('clock_source_changed')
        original=owner.context['stream_clock']
        def clock(path):
            if Path(path).resolve()!=source.resolve():raise ValueError('clock_source_scope')
            try:original(path)
            except ValueError as error:
                if str(error)!='Unresolved video stream extent':raise
            else:raise ValueError('source_clock_no_longer_unresolved')
            c=qualification['candidate_clock']
            return c['origin_pts'],Fraction(c['time_base']),Fraction(c['duration'])
        pin=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        if cfgpath.read_bytes()!=cfgraw or (mac/'config.json').read_bytes()!=macraw:raise ValueError('configuration_changed')
        with registered(owner.context,enrollment,pin):
            owner.context['stream_clock']=clock
            try:accepted=owner('enroll-next',record['arguments'])
            finally:owner.context['stream_clock']=original
        c=qualification['candidate_clock'];plan=accepted['plan']
        if (plan['source_sha256']!=digest or Fraction(plan['duration'])!=Fraction(c['duration'])
                or plan['origin_pts']!=c['origin_pts'] or Fraction(plan['time_base'])!=Fraction(c['time_base'])):
            raise ValueError('native_plan_clock_mismatch')
        save(root/'native-enrollment.json',accepted)
        owner.close()
        unit='household-video-mac-dispatch.service'
        description=subprocess.check_output(['systemctl','show',unit,'-p','ExecStart','-p','KillMode','-p','TimeoutStopUSec'],text=True)
        if 'KillMode=process' not in description or 'TimeoutStopUSec=infinity' not in description:raise ValueError('unsafe_scheduler_handoff')
        # Use the exact selected server implementation; its Scheduler validates
        # the result and plan digest under its existing journal lock.
        command=subprocess.check_output(['systemctl','show',unit,'-p','ExecStart','--value'],text=True)
        import re
        match=re.search(r'argv\[\]=/usr/bin/python3 (\S+) --root ',command)
        if not match:raise ValueError('selected_mac_server_unknown')
        script=Path(match[1]);serverpin=script.parent.name
        if hashlib.sha256(script.read_bytes()).hexdigest()!=serverpin:raise ValueError('selected_mac_server_pin')
        subprocess.run(['systemctl','stop',unit],check=True);stopped=True
        if cfgpath.read_bytes()!=cfgraw or (mac/'config.json').read_bytes()!=macraw:raise ValueError('configuration_changed')
        spec=importlib.util.spec_from_file_location('selected_mac_server',script);server=importlib.util.module_from_spec(spec);spec.loader.exec_module(server)
        provider=server.provider_type()(mcfg)
        current=next(row for row in provider.scheduler.state['parents'] if row['enrollment_id']==enrollment)
        validate(qualification,intent,current)
        save(root/'before-adoption.json',current)
        current['clock_repair']={'qualification':str(root/'qualification.json'),'script_sha256':pin,'prior_error':current['error'],'observed':time.time()}
        current.pop('hold');current['retry_at']=0
        original_callback=provider.scheduler.owner
        def replay(action,args):
            if action!='enroll-next' or args!=current['arguments']:raise ValueError('clock_repair_callback_scope')
            return accepted
        provider.scheduler.owner=replay
        try:provider.scheduler._enroll(current)
        finally:provider.scheduler.owner=original_callback
        if current['state']!='active' or current.get('hold'):raise ValueError('native_enrollment_adoption_failed')
        save(root/'result.json',{'observed':time.time(),'asset':intent['asset'],'enrollment':enrollment,'state':'native_enrollment_resumed','plan_sha256':accepted['plan_sha256'],'intervals':len(accepted['plan']['intervals']),'attempt':accepted['parent_claim']['attempt'],'generation':accepted['parent_claim']['generation'],'model_signals':0,'claim_resets':0})
    finally:
        try:
            if provider is not None:provider.close()
        finally:
            try:owner.close()
            finally:
                if stopped:subprocess.run(['systemctl','start','household-video-mac-dispatch.service'],check=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('enrollment');parser.add_argument('--on-host',action='store_true');args=parser.parse_args()
    import uuid
    if uuid.UUID(args.enrollment).hex!=args.enrollment:raise ValueError('enrollment_identity')
    if args.on_host:execute(args.enrollment)
    else:
        from start_handoff import INSTALL,remote
        here=Path(__file__).parent;files={name:(here/name).read_text() for name in ('retry_unresolved_clock.py','qualify_source_clock.py')};pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
        installed=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':files})
        launch=r'''import json,subprocess,sys
p=json.load(sys.stdin);u='household-video-source-clock-'+p['pin'][:12];environment=subprocess.check_output(['systemctl','show','household-video-index.service','-p','Environment','--value'],text=True)
import shlex
paths=next(v for v in shlex.split(environment) if v.startswith('PYTHONPATH='))
subprocess.run(['systemd-run','--unit='+u,'--collect','--property=TimeoutStopSec=infinity','/usr/bin/env',paths,'/usr/bin/python3',p['script'],p['enrollment'],'--on-host'],check=True);print(json.dumps({'unit':u,'enrollment':p['enrollment'],'mac_required':False}))'''
        print(json.dumps(remote('pumped-piglet',launch,{'pin':pin,'script':installed['retry_unresolved_clock.py'],'enrollment':args.enrollment})))
