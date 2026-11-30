"""Read existing remote authority files; service observations are not model slots."""
import hashlib
import math
from pathlib import Path
from typing import Callable

try:
    from .native_routes import read, validate_registry
except ImportError:
    from native_routes import read, validate_registry

BACKENDS = ('chief-horse-host/cpu', 'fun-bedbug-ct112/cpu', 'pve-vm107/cpu', 'still-fawn-vm108/cpu')
SELECTED = frozenset(('launch_intent','running','held_launch_unknown','retry_intent',
    'held_retry_unknown','child_launch_intent','held_child_unknown','held_controller_exit',
    'held_continuation','continuation_prepared','prepared','held_preparation','held_job_evidence'))


def observation(stamp: float, clock: Callable[[], float], state: str, items: dict) -> dict:
    """Preserve original clock and strict thirty-second producer validity."""
    captured = clock()
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or not 0 <= stamp <= captured:
        raise ValueError('remote_clock')
    fresh = captured-stamp <= 30
    return {'observed':stamp,'captured':captured,'reason':'fresh' if fresh else 'stale',
            'state':state,'items':items if fresh else {}}


def service(base: Path, root: Path, backend: str, digest: str) -> dict:
    """Join native request, immutable launch identity and current unit snapshot."""
    request, raw = read(base/'package/job/request.json',root)
    identity, identity_raw = read(base/'fleet-control/identity.json',root)
    status, status_raw = read(base/'fleet-control/status.json',root)
    if (hashlib.sha256(raw).hexdigest()!=digest or request['backend']!=backend
            or identity['request_sha256']!=digest or status.get('run_id')!=identity['run_id']
            or identity.get('initialized') is not True):
        raise ValueError('remote_identity')
    unit=status['unit']
    if unit['Id']!=identity['unit'].removesuffix('.service')+'.service':
        raise ValueError('remote_unit')
    pid=unit['MainPID']
    if not isinstance(pid,str) or not pid.isdecimal():raise ValueError('remote_pid')
    if unit['ActiveState']=='active' and unit['LoadState']=='loaded' and int(pid)>0:
        state='remote_service_active';count=1
    elif unit['ActiveState'] in ('inactive','failed') and pid=='0':
        state='remote_service_inactive';count=0
    else:raise ValueError('remote_unit_unresolved')
    for path,expected in ((base/'fleet-control/identity.json',identity_raw),(base/'fleet-control/status.json',status_raw)):
        if path.read_bytes()!=expected:raise ValueError('remote_observation_changed')
    return {'observed':status['at'],'state':state,'count':count}


def fleet(runtime: Path, clock: Callable[[],float]) -> dict:
    """A positive service lower bound survives missing siblings, with coverage."""
    root=runtime/'remote-dispatch';ledger,raw=read(root/'native-fleet-control/ledger.json',runtime,4<<20)
    jobs=ledger['jobs']
    if not isinstance(jobs,dict) or len(jobs)>8192:raise ValueError('remote_inventory_bound')
    selected=[row for row in jobs.values() if row.get('phase') in SELECTED]
    if len(selected)>128:raise ValueError('remote_active_bound')
    result={}
    for backend in BACKENDS:
        rows=[row for row in selected if row.get('backend')==backend]
        valid=[];missing=0
        for row in rows:
            try:
                item=service(Path(row['base']),runtime,backend,row['request_sha256'])
                age=clock()-item['observed']
                if not 0<=age<=30:raise ValueError('remote_stale')
                valid.append(item)
            except (OSError,ValueError,KeyError,TypeError,AttributeError):missing+=1
        # Scheduling holds are independently observed control facts, never OS idle.
        result[('remote_control',backend)]=observation(ledger['observed'],clock,
            'remote_held' if rows and all(row['phase'].startswith('held') for row in rows) else 'remote_observation_missing',
            {'selected_jobs':len(rows),'missing_service_observations':missing})
        if valid:
            result[('remote_service',backend)]=observation(min(v['observed'] for v in valid),clock,
                'remote_service_partial' if missing else ('remote_service_active' if any(v['count'] for v in valid) else 'remote_service_inactive'),
                {'observed_services':sum(v['count'] for v in valid),'observed_service_records':len(valid),
                 'missing_service_observations':missing})
        else:result[('remote_service',backend)]={'reason':'service_observation_missing'}
    current,_=read(root/'native-fleet-control/ledger.json',runtime,4<<20)
    def selected_identity(values):
        return sorted((v.get('backend',''),v.get('base',''),v.get('request_sha256',''),v.get('phase','')) for v in values.values() if v.get('phase') in SELECTED)
    if selected_identity(current['jobs'])!=selected_identity(jobs):raise ValueError('remote_inventory_changed')
    return result


def adopter(runtime: Path, clock: Callable[[],float]) -> dict:
    """Positive child polls or a matching reaped record; never supervisor PID."""
    root=runtime/'remote-adopter';progress,raw=read(root/'progress.json',runtime)
    active,active_raw=read(root/'active.json',runtime)
    phase=progress['phase'];pid=progress.get('active_pid')
    if phase=='adopting':
        if (type(pid) is not int or pid<=0 or active.get('pid')!=pid
                or active.get('all_reaped') is not False
                or not progress['started']<=active['started']<=active['observed']<=progress['observed']):
            raise ValueError('adopter_child_binding')
        stamp=min(progress['observed'],active['observed']);count=1;state='remote_adopting'
    elif phase=='watching' and pid is None and active.get('pid') is None and active.get('all_reaped') is True:
        # Reaped is durable; fresh watching poll establishes no currently owned attempt.
        if active['observed']>progress['observed']:raise ValueError('adopter_handoff')
        stamp=progress['observed'];count=0;state='stopped' if progress.get('stopped') is True else 'remote_adoption_watching'
    else:raise ValueError('adopter_state_unresolved')
    if (root/'progress.json').read_bytes()!=raw or (root/'active.json').read_bytes()!=active_raw:
        raise ValueError('adopter_generation_changed')
    return observation(stamp,clock,state,{'active_processes':count})


def load(runtime: Path, clock: Callable[[],float]) -> dict:
    """Optional components fail independently of queue and each other."""
    try:result=fleet(runtime,clock)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        result={('remote_service',backend):{'reason':'invalid'} for backend in BACKENDS}
    try:result[('remote_adoption','library')]=adopter(runtime,clock)
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        result[('remote_adoption','library')]={'reason':'invalid'}
    return result


def physical(runtime: Path, registry_path: str, clock: Callable[[],float]) -> dict:
    """Resolve current host consumer through selected service and preparation ID."""
    import plistlib
    registry,_=read(Path(registry_path),runtime)
    validate_registry(registry,runtime)
    route=next(row for row in registry['routes'] if row['backend']=='still-fawn-host/cpu' and row['kind']=='original_preparation')
    plist_path=Path(route['authority']['launch_agent']);plist_raw=plist_path.read_bytes()
    args=plistlib.loads(plist_raw)['ProgramArguments'];cfg_path=Path(args[args.index('--config')+1])
    cfg,cfg_raw=read(cfg_path,runtime)
    control=runtime/'remote-dispatch/still-host-preparation/control/first'
    envelope,envelope_raw=read(control/'job.json',runtime);issued=envelope['issued']
    request,raw=read(Path(issued['request']),runtime)
    if hashlib.sha256(raw).hexdigest()!=issued['request_sha256'] or request['backend']!='still-fawn-host/cpu':
        raise ValueError('physical_preparation_identity')
    ident=request['request_id']
    if not isinstance(ident,str) or len(ident)!=32 or any(c not in '0123456789abcdef' for c in ident):raise ValueError('physical_request_id')
    base=Path(cfg['consumer']['consumer_root'])/ident
    intent,_=read(base/'export-intent.json',runtime)
    prepared,_=read(base/'prepared.json',runtime)
    native,native_raw=read(base/'package/job/request.json',runtime)
    if (intent['preparation_request_sha256']!=issued['request_sha256']
            or prepared['request_sha256']!=hashlib.sha256(native_raw).hexdigest()
            or any(native['claim'].get(k)!=request['claim'].get(k) for k in ('asset','attempt','generation','source_version'))):
        raise ValueError('physical_consumer_binding')
    value=service(base,runtime,'still-fawn-host/cpu',prepared['request_sha256'])
    if plist_path.read_bytes()!=plist_raw or cfg_path.read_bytes()!=cfg_raw or (control/'job.json').read_bytes()!=envelope_raw:
        raise ValueError('physical_generation_changed')
    return observation(value['observed'],clock,value['state'],{'observed_services':value['count'],
        'observed_service_records':1,'missing_service_observations':0})
