"""Bounded read-only preparation snapshots; no media reads or process sampling."""
import hashlib
import json
import math
import plistlib
from pathlib import Path
from typing import Any, Callable

CaptureClock = float | Callable[[],float]

PREPARATION_BACKENDS=frozenset(('mac-cpu','still-fawn-host/cpu'))


def read(path: Path, root: Path, limit: int=1<<20) -> tuple[dict,bytes]:
    """Read an existing authority artifact within its approved runtime."""
    if not path.resolve().is_relative_to(root.resolve()):raise ValueError('route_path')
    with path.open('rb') as stream:raw=stream.read(limit+1)
    if len(raw)>limit:raise ValueError('route_size')
    return json.loads(raw),raw


def number(value: Any) -> int:
    if type(value) is not int or value<0:raise ValueError('route_count')
    return value


def snapshot(stamp: Any, now: CaptureClock, items: dict) -> dict:
    now=now() if callable(now) else now
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or not 0<=stamp<=now:raise ValueError('route_clock')
    return {'observed':stamp,'captured':now,'reason':'verified_snapshot','state':'other','items':{k:number(v) for k,v in items.items()}}



def initial_child(row: dict, cfg: dict, root: Path, now: CaptureClock) -> dict:
    """Bound child lifecycle, never a byte counter or a claim of process activity."""
    token=row['token']
    if not isinstance(token,str) or not token or cfg.get('supervisor_attempt')!=token:
        raise ValueError('initial_config_attempt')
    path=Path(row['root'])/'progress.json'
    if path.exists():
        value,_=read(path,root)
        if value.get('supervisor_attempt')!=token:raise ValueError('initial_progress_attempt')
        states={'reading_extent':'initial_reading','waiting_for_native_metadata':'initial_metadata_wait'}
        if value.get('phase') not in states:raise ValueError('initial_phase')
        stamp=value['observed'];phase=states[value['phase']]
    else:stamp=row['started'];phase='initial_dispatched'
    captured=now() if callable(now) else now
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or not 0<=stamp<=captured:
        raise ValueError('initial_clock')
    return {'observed':stamp,'phase':phase}


def initial_group(records: list[dict], total: int, sources: int, observed_sources: int) -> dict:
    """All uncheckpointed sources need an explained, independently timed state."""
    if not records:return {'reason':'not_provided'}
    if any('reason' in row for row in records):return {'reason':'invalid'}
    phases={row['phase'] for row in records}
    phase=next(iter(phases)) if len(phases)==1 else 'initial_mixed'
    return {'observed':min(row['observed'] for row in records),'phase':phase,
        'counts':{'initial_sources':len(records),'scope_sources':sources,'planned_target_bytes':total,
                  'observed_range_sources':observed_sources,
                  'first_extent_sources':sum(row['phase']=='initial_reading' for row in records),
                  'metadata_wait_sources':sum(row['phase']=='initial_metadata_wait' for row in records),
                  'awaiting_progress_sources':sum(row['phase']=='initial_dispatched' for row in records)}}


def mac(runtime: Path, now: CaptureClock) -> dict:
    """Active-job prefix snapshots; their min clock never borrows pool heartbeat."""
    root=runtime/'stage-feeder';pool,raw=read(root/'preparation-pool.json',root,4<<20)
    jobs=pool['jobs'];active=[row for row in jobs.values() if row['state']=='running']
    if len(active)>64:raise ValueError('route_job_bound')
    if not active:return {'reason':'not_provided'}  # Empty pool is not a measured byte snapshot.
    prefix=total=0;clocks=[];pending=0;observed_sources=0;starting=0;missing=0;initial=[]
    for row in active:
        job=Path(row['root']);cfg,_=read(job/'config.json',root)
        version=json.loads(row['version'])
        if (cfg['preparation_single_asset']!=row['asset'] or Path(cfg['preparation_job_root']).resolve()!=job.resolve()
                or not isinstance(version,list) or len(version)!=4):raise ValueError('route_source_binding')
        total+=number(version[2])
        folder=root/'sources'/hashlib.sha256((row['asset']+row['version']).encode()).hexdigest()
        if not (folder/'ranges.json').exists():
            try:initial.append(initial_child(row,cfg,root,now))
            except (OSError,ValueError,KeyError,TypeError,AttributeError):initial.append({'reason':'invalid'})
            if 0<=(now() if callable(now) else now)-row['started']<=30:starting+=1
            else:missing+=1
            continue
        ranges,ranges_raw=read(folder/'ranges.json',root)
        selected,_=read(folder/'selected.json',root);item=selected['item']
        uid={k:item[k] for k in ('asset','owner','library','path','modified','bytes','external_checksum')}
        if (item['asset']!=row['asset'] or [item['path'],item['modified'],item['bytes'],item['external_checksum']]!=version
                or ranges['version']!=hashlib.sha256(json.dumps(uid,sort_keys=True,separators=(',',':')).encode()).hexdigest()):
            raise ValueError('route_range_version')
        cursor=0
        for extent in ranges['ranges']:
            if extent['offset']!=cursor or not isinstance(extent['sha256'],str) or len(extent['sha256'])!=64:
                raise ValueError('route_range_contiguity')
            cursor+=number(extent['length'])
        if cursor!=number(ranges['offset']) or cursor>number(item['bytes']):raise ValueError('route_extent_binding')
        if (folder/'ranges.json').read_bytes()!=ranges_raw:raise ValueError('route_range_changed')
        prefix+=cursor;pending+=int(bool(ranges.get('pending_post_access',False)));observed_sources+=1
        clocks.append(max((x['lock_released'] for x in ranges['ranges']),default=row['started']))
    current,_=read(root/'preparation-pool.json',root,4<<20)
    def bindings(value: dict) -> list:
        rows=[row for row in value['jobs'].values() if row['state']=='running']
        if len(rows)>64:raise ValueError('route_job_bound')
        return sorted((row['asset'],row['version'],row['root'],row.get('token','')) for row in rows)
    if bindings(current)!=bindings(pool):raise ValueError('route_pool_changed')
    lifecycle=initial_group(initial,total,len(active),observed_sources)
    if not clocks:return {'reason':'not_provided','_initial':lifecycle}
    result=snapshot(min(clocks),now,{'retained_staged_prefix_bytes':prefix,'target_bytes':total,
                                    'sources':len(active),'observed_sources':observed_sources,'post_access_pending_sources':pending,'starting_sources':starting,'missing_snapshot_sources':missing})
    if not pending and observed_sources==len(active):result['items']['verified_prefix_bytes']=prefix
    result['_initial']=lifecycle
    return result


def physical(runtime: Path, now: CaptureClock) -> dict:
    """Current direct-to-host job identity, controller state and verified prefix."""
    root=runtime/'remote-dispatch/still-host-preparation'
    control=root/'control/first';status,status_raw=read(control/'status.json',root)
    envelope,job_raw=read(control/'job.json',root);issued=envelope['issued']
    job=Path(issued['directory']);request,raw=read(Path(issued['request']),root)
    if hashlib.sha256(raw).hexdigest()!=issued['request_sha256'] or request['backend']!='still-fawn-host/cpu' or request['claim']!=issued['claim']:
        raise ValueError('route_request_binding')
    progress,_=read(job/'preparation-progress.json',root)
    if progress['request_sha256']!=issued['request_sha256']:raise ValueError('route_progress_binding')
    offset=number(progress['offset']);total=number(request['native']['bytes']);cursor=0
    for extent in progress['confirmed_extents']:
        if (extent['request_sha256']!=issued['request_sha256'] or extent['status']!='complete'
                or extent['offset']!=cursor or extent['actual_bytes']!=extent['length']
                or not isinstance(extent['sha256'],str) or len(extent['sha256'])!=64):raise ValueError('route_verified_extent')
        cursor+=number(extent['length'])
    if cursor!=offset or offset>total:raise ValueError('route_verified_prefix')
    if (control/'job.json').read_bytes()!=job_raw or (control/'status.json').read_bytes()!=status_raw:raise ValueError('route_generation_changed')
    result={'bytes':snapshot(progress['observed'],now,{'verified_prefix_bytes':offset,'retained_staged_prefix_bytes':offset,'target_bytes':total,'sources':1,'observed_sources':1,'post_access_pending_sources':0})}
    if status.get('request')==issued['request']:
        result['controller']=status
    else:result['controller_reason']='unbound_generation'
    return result


def load(runtime: Path, now: CaptureClock, source_host: str | None=None, registry: str | None=None) -> dict:
    """Isolate unavailable routes; a backend never borrows another's clocks."""
    result={}
    if registry is not None:
        native,_=read(Path(registry),runtime)
        if native['schema']!='native-video-preparation-routes-v1':raise ValueError('preparation_registry_schema')
        validate_registry(native,runtime)
        captured=now() if callable(now) else now
        result['_registry']={'reason':'fresh','observed':captured,'captured':captured,'state':'other','items':{}}
    else:result['_registry']={'reason':'not_provided'}
    if source_host is None or source_host.rsplit('@',1)[-1]!='pumped-piglet.maas':
        result.update({backend:{'reason':'source_binding_unavailable'} for backend in PREPARATION_BACKENDS})
        return result
    for backend,reader in (('mac-cpu',mac),('still-fawn-host/cpu',physical)):
        try:result[backend]=reader(runtime,now)
        except (OSError,ValueError,KeyError,TypeError,AttributeError):result[backend]={'reason':'invalid'}
    if set(result)-{'_registry'}!=PREPARATION_BACKENDS:raise ValueError('preparation_registry_unmapped')
    return result


def validate_inventory(registered: set[str]) -> None:
    """A newly registered preparation backend needs an explicit native mapper."""
    if registered!=PREPARATION_BACKENDS:raise ValueError('preparation_registry_unmapped')


def validate_registry(native: dict, runtime: Path) -> None:
    """Bind route identities and current service selectors, not a backend set."""
    expected={'piglet-to-mac-originals':'mac-cpu','piglet-to-still-host-originals':'still-fawn-host/cpu'}
    routes=native['routes'];ids=[r['id'] for r in routes]
    if len(ids)!=len(set(ids)):raise ValueError('duplicate_route_id')
    original=[r for r in routes if r['kind']=='original_preparation']
    if {r['id'] for r in original}!=set(expected):raise ValueError('preparation_route_unmapped')
    classifier=native['cache_upload_classification']
    if classifier['kind']!='cache_upload' or classifier['included_in_original_preparation'] is not False:raise ValueError('upload_classification')
    if any(r['kind'] not in ('original_preparation','cache_upload') for r in routes):raise ValueError('route_kind')
    selections={}
    for route in original:
        if route['backend']!=expected[route['id']] or route['source']!={'host':'pumped-piglet.maas','kind':'authorized_original'}:
            raise ValueError('route_source_identity')
        authority=route['authority'];registered,registered_raw=read(Path(authority['registration_config']),runtime)
        if hashlib.sha256(registered_raw).hexdigest()!=authority['registration_config_sha256']:raise ValueError('registration_config_digest')
        plist_path=Path(authority['launch_agent'])
        with plist_path.open('rb') as stream:raw=stream.read(65537)
        if len(raw)>65536:raise ValueError('route_plist_size')
        plist=plistlib.loads(raw);args=plist['ProgramArguments'];flag=authority['config_selector']['argument']
        if plist.get('Label')!=authority['service_label'] or flag!='--config' or args.count(flag)!=1 or args.index(flag)+1>=len(args):
            raise ValueError('route_service_selector')
        module='cricket.feed_supervisor' if route['backend']=='mac-cpu' else 'photo_geometry.remote_preparation_service'
        if args.count('-m')!=1 or args.index('-m')+1>=len(args) or args[args.index('-m')+1]!=module:raise ValueError('route_service_module')
        config_path=Path(args[args.index(flag)+1]);cfg,cfg_raw=read(config_path,runtime)
        if route['backend']=='mac-cpu':
            if cfg['source_host'].rsplit('@',1)[-1]!=route['source']['host'] or Path(cfg['runtime']).resolve()!=runtime.resolve():raise ValueError('route_source_config')
            destination=route['destination']
            if destination['host']!='local-mac' or destination['kind']!='verified_local_cache' or Path(destination['root']).resolve()!=(runtime/'stage-feeder').resolve():raise ValueError('route_destination')
        else:
            selector=authority['destination_selector'];owner,owner_raw=read(Path(cfg[selector['config_field']]),runtime)
            if hashlib.sha256(owner_raw).hexdigest()!=cfg[selector['sha256_field']]:raise ValueError('route_owner_digest')
            destination=route['destination']
            if (owner[selector['backend_field']]!=route['backend'] or owner[selector['host_field']]!=destination['host'] or owner[selector['root_field']]!=destination['root'] or destination['kind']!='verified_remote_cache'):
                raise ValueError('route_owner_destination')
            selections['physical_source_plist']=str(Path(owner['source_service_plist']).resolve())
        if plist_path.read_bytes()!=raw or config_path.read_bytes()!=cfg_raw:raise ValueError('route_selection_changed')
        selections[route['backend']]=str(plist_path.resolve())
    if selections['physical_source_plist']!=selections['mac-cpu']:raise ValueError('route_source_authority')
