"""Read-only native snapshots for the visual flow; never manufacture process state."""

import json
import math
import plistlib
from xml.parsers.expat import ExpatError
from pathlib import Path
from typing import Any, Callable

try:
    from .pipeline_metrics import observed_local_workers
    from .source_policy_metrics import selected_source
    from . import native_routes, remote_flow, prepared_rate
except ImportError:
    from pipeline_metrics import observed_local_workers
    from source_policy_metrics import selected_source
    import native_routes
    import remote_flow
    import prepared_rate

CaptureClock = float | Callable[[],float]

PREFIX = 'knowledge_index_video_'
METRIC_NAMES = tuple(PREFIX + name for name in (
    'flow_items', 'flow_observed_timestamp_seconds', 'flow_state',
    'flow_observation_available', 'flow_rate_per_second', 'flow_capture_timestamp_seconds', 'flow_state_code',
))
NODES = ('mac-cpu', 'still-fawn-host/cpu', 'still-fawn-vm108/cpu', 'chief-horse-host/cpu',
         'fun-bedbug-ct112/cpu', 'pve-vm107/cpu')
STATES = frozenset(('initial_reading','initial_metadata_wait','initial_dispatched','initial_mixed','prepared_source_known','prepared_source_partial','prepared_source_uncertain','remote_service_active','remote_service_inactive','remote_service_partial','remote_held','remote_observation_missing','remote_adopting','remote_adoption_watching','consuming_cached_source', 'remote_source_ready', 'retry_wait', 'preparing_independent_sources', 'starting', 'source_ready', 'access', 'preparing', 'reading',
                   'reading_extent', 'copying', 'checking', 'verifying', 'checkpoint',
                   'checkpointing', 'waiting', 'input_wait', 'admission_wait',
                   'peer_hold', 'paused', 'stopped', 'closed', 'draining', 'active',
                   'idle', 'publishing', 'publish', 'running', 'source_io_hold',
                   'supervisor_feeding', 'supervisor_recovering', 'supervisor_stopped', 'supervisor_waiting', 'supervisor_unmapped',
                   'failed', 'recovering', 'extracting', 'waiting_for_protected_peer_recovery', 'other'))


STATE_SCHEMA='video-flow-phase-v1'
PHASES = {
    0: ('Idle', ('idle', 'closed')),
    1: ('Preparing', ('preparing', 'reading', 'reading_extent', 'copying', 'staging', 'preparing_independent_sources')),
    2: ('Checking access', ('access', 'checking')),
    3: ('Verifying', ('verifying', 'checkpoint', 'checkpointing')),
    4: ('Input wait', ('input_wait',)),
    5: ('Admission wait', ('admission_wait',)),
    6: ('Peer hold', ('peer_hold', 'source_io_hold', 'waiting_for_protected_peer_recovery')),
    7: ('Paused / stopped', ('paused', 'stopped')),
    8: ('Working', ('active', 'running', 'extracting', 'publishing', 'publish')),
    9: ('Draining', ('draining',)),
    10: ('Starting', ('starting', 'recovering')),
    11: ('Waiting', ('waiting',)),
    12: ('Failure reported', ('failed',)),
    13: ('Native state', ('other', 'source_ready')),
    14: ('Last ctrl: feeding', ('supervisor_feeding',)),
    15: ('Last ctrl: recovery', ('supervisor_recovering',)),
    16: ('Last ctrl: stopped', ('supervisor_stopped',)),
    17: ('Last ctrl: waiting', ('supervisor_waiting',)),
    18: ('Controller unmapped', ('supervisor_unmapped',)),
    19: ('Retry wait', ('retry_wait',)),
    20: ('Consuming source', ('consuming_cached_source',)),
    21: ('Source prepared', ('remote_source_ready',)),
    22: ('Service active', ('remote_service_active',)),
    23: ('Service stopped', ('remote_service_inactive',)),
    24: ('Partial services', ('remote_service_partial',)),
    25: ('Held', ('remote_held',)),
    26: ('No service sample', ('remote_observation_missing',)),
    27: ('Adopting', ('remote_adopting',)),
    28: ('Watching returns', ('remote_adoption_watching',)),
    #29 is reserved for the panel-only historical complete-byte proof.
    30: ('Partial rate window', ('prepared_source_partial',)),
    31: ('Rate incomplete', ('prepared_source_uncertain',)),
    32: ('Measured source rate', ('prepared_source_known',)),
    33: ('First extent', ('initial_reading',)),
    34: ('Metadata wait', ('initial_metadata_wait',)),
    35: ('Awaiting child', ('initial_dispatched',)),
    36: ('Initial work', ('initial_mixed',)),
}
PHASE_CODES={state:code for code,(_,states) in PHASES.items() for state in states}


def _clock(value: Any, now: float) -> tuple[float, str]:
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError('observation_clock')
    return value, 'fresh' if 0 <= now - value <= 30 else 'stale'


def _number(value: Any) -> int:
    if type(value) is not int or value < 0:
        raise ValueError('native_count')
    return value


def _observation(value: dict, now: CaptureClock, clock: str, phase: str,
                 counts: dict[str, Any]) -> dict:
    captured=now() if callable(now) else now
    stamp, reason = _clock(value[clock], captured)
    state = value[phase]
    if not isinstance(state, str):
        raise ValueError('native_phase')
    measured = {kind: _number(count) for kind, count in counts.items()}
    return {'observed': stamp, 'captured':captured, 'reason': reason, 'state': state if state in STATES else 'other',
            'items': measured if reason == 'fresh' else {}}


def transport(value: Any, now: CaptureClock) -> dict:
    """Validate shared settled-receipt throughput, never attribute it to a node."""
    if value is None:return {'reason':'not_provided'}
    try:
        if value['schema']!='native-preparation-transfer-flow-v1' or value['scope']!='household_video_source_ledger':
            raise ValueError('transport_scope')
        if value['state'] not in ('known','partial') or value.get('reasons'):
            raise ValueError('transport_unknown')
        observed_now=now() if callable(now) else now
        start,end,span,rate=(value[k] for k in ('window_start','window_end','window_seconds','settlement_rate_bytes_per_second'))
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in (start,end,span,rate)):
            raise ValueError('transport_number')
        requested=value['requested_window_seconds'];coverage_start=value['coverage_start']
        if value['observed']!=end or requested!=300 or type(coverage_start) not in (int,float) or not math.isfinite(coverage_start) or coverage_start<0 or coverage_start>start:
            raise ValueError('transport_clock')
        coverage=value['coverage']
        if coverage=='complete':
            if not math.isclose(span,requested,abs_tol=1e-5):raise ValueError('coverage_window')
        elif coverage=='partial_since_native_observation_start':
            if span>requested or not math.isclose(start,coverage_start,abs_tol=1e-5):raise ValueError('coverage_window')
        else:raise ValueError('coverage_state')
        received=_number(value['actual_received_bytes'])
        if span<=0 or start<0 or end>observed_now or rate<0 or abs(end-start-span)>1e-5 or not math.isclose(rate,received/span,rel_tol=1e-6,abs_tol=1e-6):
            raise ValueError('transport_window')
        out=_observation({'observed':value['observed'],'phase':'other'},observed_now,'observed','phase',
                         {'actual_received_bytes':received,'retained_verified_range_bytes':_number(value['retained_verified_range_bytes'])})
        if out['reason']=='fresh':out['rates']={'bytes':rate}
        return out
    except (ValueError,KeyError,TypeError):return {'reason':'invalid'}


def supervisor(config: dict, now: CaptureClock) -> dict:
    """Read last controller state; selected runtime is not current PID proof."""
    if not config.get('source_policy_launch_agent'):
        return {'reason':'not_provided'}
    try:
        selected=selected_source(config)
        plist_path,plist_raw,_,_,cfg_path,cfg_raw,_,_,runtime=selected
        path=runtime/'stage-feeder/supervisor/state.json'
        with path.open('rb') as stream:raw=stream.read((1<<20)+1)
        if len(raw)>(1<<20):raise ValueError('supervisor_size')
        value=json.loads(raw);phase=value['phase']
        if not isinstance(phase,str):raise ValueError('supervisor_phase')
        if phase in ('feeding','starting_generation','yield_at_extent'):
            phase='supervisor_feeding'
        elif phase.startswith('automatic_source_recovery_'):
            phase='supervisor_recovering'
        elif phase in ('service_shutdown','service_stopped','stopped'):
            phase='supervisor_stopped'
        elif phase in ('awaiting_new_grant_after_stop','awaiting_allowance','existing_independent_feeder_active','waiting_for_cumulative_ledger_handoff','generation_already_yielded','reaped'):
            phase='supervisor_waiting'
        else:phase='supervisor_unmapped'
        if plist_path.read_bytes()!=plist_raw or cfg_path.read_bytes()!=cfg_raw:
            raise ValueError('source_selection_changed')
        return _observation({'observed':value['observed'],'phase':phase},now,'observed','phase',{})
    except (OSError,ValueError,KeyError,TypeError,AttributeError,plistlib.InvalidFileException,ExpatError):
        return {'reason':'invalid'}


def load(config: dict, consumer: dict | None, now: CaptureClock, capture_clock: Callable[[],float] | None=None) -> dict:
    """Only current configured snapshots; raw serial ready_sources is not runnable."""
    if capture_clock is not None:now=capture_clock
    result = {('preparation', 'library'): {'reason': 'not_provided'},
              ('ready', 'library'): {'reason': 'not_provided'},
              ('ready', 'mac-cpu'): {'reason': 'not_provided'},
              ('publication', 'mac-cpu'): {'reason': 'not_provided'},
              ('transport', 'household-ledger'): {'reason':'not_provided'},
              ('prepared_source_arrivals','mac-cpu'):{'reason':'not_provided'},
              ('preparation_initial','mac-cpu'):{'reason':'not_provided'}}
    result.update({('compute', node): {'reason': 'not_provided'} for node in NODES})
    if config.get('_observation_overlay_invalid'):
        return {key: {'reason': 'invalid'} for key in result}
    result[('source_supervisor','library')] = supervisor(config,now)
    if config.get('source_policy_launch_agent'):
        try:
            selection=selected_source(config);runtime=selection[-1]
            remote_clock=now if callable(now) else lambda:now
            result.update(remote_flow.load(runtime,remote_clock))
            if config.get('flow_preparation_registry'):
                try:result[('remote_service','still-fawn-host/cpu')]=remote_flow.physical(runtime,config['flow_preparation_registry'],remote_clock)
                except (OSError,ValueError,KeyError,TypeError,AttributeError):
                    result[('remote_service','still-fawn-host/cpu')]={'reason':'service_observation_missing'}
            for backend,route in native_routes.load(runtime,now,selection[6].get('source_host'),config.get('flow_preparation_registry')).items():
                if backend=='_registry':
                    result[('preparation_registry','library')]=route
                    continue
                result[('preparation_bytes',backend)]=route.get('bytes',route)
                if '_initial' in route:
                    initial=route['_initial']
                    if 'reason' in initial:result[('preparation_initial',backend)]=initial
                    else:result[('preparation_initial',backend)]=_observation(initial,now,'observed','phase',initial['counts'])
                if 'controller' in route:
                    control=dict(route['controller'])
                    result[('preparation_control',backend)]=_observation(control,now,'observed','phase',{})
                elif 'controller_reason' in route:
                    result[('preparation_control',backend)]={'reason':route['controller_reason']}
        except (OSError,ValueError,KeyError,TypeError,AttributeError,plistlib.InvalidFileException,ExpatError):
            result[('preparation_registry','library')]={'reason':'invalid'}
    path = config.get('flow_preparation_progress') or config.get('pipeline_feeder_progress')
    if path:
        try:
            with Path(path).open('rb') as stream:
                raw = stream.read((1 << 20) + 1)
            if len(raw) > (1 << 20):
                raise ValueError('snapshot_size')
            prep = json.loads(raw)
            result[('transport','household-ledger')]=transport(prep.get('transfer_flow'),now)
            if prep.get('role') != 'source-preparation':
                if config.get('flow_preparation_progress'):
                    raise ValueError('preparation_schema')
                # Existing owner-bound serial progress supports only its phase
                # and clock, never strict runnable readiness or process counts.
                result[('preparation', 'library')] = _observation(prep, now, 'observed', 'phase', {})
                prep = None
            if prep is not None:
                result[('prepared_source_arrivals','mac-cpu')]=prepared_rate.load(prep.get('prepared_source_flow'),now if callable(now) else lambda:now)
            for component, fields in (
                ('preparation', {'active_processes': 'active_workers'}),
                ('ready', {'runnable_sources': 'ready_claimable_sources',
                           'held_sources': 'held_ready_sources',
                           'claimed_sources': 'claimed_checkpoint_sources'}),
            ):
                try:
                    if prep is None:
                        continue
                    counts = {kind: prep[field] for kind, field in fields.items() if field in prep}
                    if component == 'preparation' and prep.get('unknown_owned_preparations', 0):
                        counts.pop('active_processes', None)
                    if not counts and component != 'preparation':
                        continue
                    if prep.get('all_reaped') and counts.get('active_processes', 0):
                        raise ValueError('reaped_preparation_conflict')
                    clock = 'ready_observed' if component == 'ready' else 'observed'
                    if clock not in prep:
                        continue
                    result[(component, 'library')] = _observation(prep, now, clock, 'phase', counts)
                except (ValueError, KeyError, TypeError):
                    result[(component, 'library')] = {'reason': 'invalid'}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            for component in ('preparation', 'ready', 'prepared_source_arrivals'):
                result[(component, 'mac-cpu' if component=='prepared_source_arrivals' else 'library')] = {'reason': 'invalid'}
    if consumer is not None and not isinstance(consumer, dict):
        result[('compute', 'mac-cpu')] = {'reason': 'invalid'}
        result[('publication', 'mac-cpu')] = {'reason': 'invalid'}
        consumer = None
    if consumer is not None:
        try:
            count = observed_local_workers(consumer)
            result[('compute', 'mac-cpu')] = _observation(
                consumer, now, 'observed', 'phase', {'active_processes': count})
        except (ValueError, KeyError, TypeError):
            result[('compute', 'mac-cpu')] = {'reason': 'invalid'}
        if 'runnable_state' in consumer:
            try:
                if consumer.get('flow_scope')!='coordinator_owned_jobs' or consumer['runnable_state']!='known':
                    raise ValueError('runnable_observation_unknown')
                result[('ready','mac-cpu')]=_observation(
                    {'observed':consumer['runnable_observed'],'phase':'other'},now,'observed','phase',
                    {'runnable_chunks':consumer['runnable_chunks']})
            except (ValueError,KeyError,TypeError):result[('ready','mac-cpu')]={'reason':'invalid'}
        if 'publication_pending_state' in consumer:
            try:
                if consumer.get('flow_scope')!='coordinator_owned_jobs' or consumer['publication_pending_state']!='known':
                    raise ValueError('publication_queue_unknown')
                counts={k:_number(consumer['publication_queue'][k]) for k in ('queued','publishing','retry_wait','held_recovery')}
                total=_number(consumer['publication_pending_outputs'])
                if sum(counts.values())!=total:raise ValueError('publication_queue_total')
                result[('publication_queue','mac-cpu')]=_observation(
                    {'observed':consumer['publication_pending_observed'],'phase':'other'},now,'observed','phase',
                    {'pending_outputs':total,**counts})
            except (ValueError,KeyError,TypeError):result[('publication_queue','mac-cpu')]={'reason':'invalid'}
        supply = consumer.get('slot_supply')
        if 'runnable_state' not in consumer and isinstance(supply, dict) and 'runnable_chunks' in supply:
            try:
                result[('ready', 'mac-cpu')] = _observation(
                    {'observed': supply.get('observed', consumer['observed']), 'phase': 'other'},
                    now, 'observed', 'phase', {'runnable_chunks': supply['runnable_chunks']})
            except (ValueError, KeyError, TypeError):
                result[('ready', 'mac-cpu')] = {'reason': 'invalid'}
        if 'publication_observed' in consumer:
            try:
                count = observed_local_workers({'workers': consumer['publication_workers'],
                                                'all_reaped': consumer.get('all_reaped', False)})
                result[('publication', 'mac-cpu')] = _observation(
                    consumer, now, 'publication_observed', 'publication_state',
                    {'active_processes': count})
            except (ValueError, KeyError, TypeError):
                result[('publication', 'mac-cpu')] = {'reason': 'invalid'}
    # Remote completions and configured slots do not establish current remote
    # processes. No remote observer or rate measurement is invented here.
    return result


def render(data: dict, gauge: Callable, base: dict[str, str]) -> None:
    """Availability flags are not counts; no negative display sentinel is exported."""
    for (component, node), value in sorted(data.items()):
        labels = {**base, 'component': component, 'node': node}
        gauge('flow_observation_available', 'Native flow snapshot availability, not worker activity.',
              [({**labels, 'reason': value['reason']}, int(value['reason'] in ('fresh','verified_snapshot')))])
        if 'captured' in value:
            gauge('flow_capture_timestamp_seconds','Actual component read completion clock; never a producer timestamp rewrite.',[(labels,value['captured'])])
        if 'observed' in value:
            gauge('flow_observed_timestamp_seconds', 'Original component observation clock; reporter refresh is separate.',
                  [(labels, value['observed'])])
        if value['reason'] in ('fresh','verified_snapshot'):
            gauge('flow_items', 'Explicit native counts; runnable candidates exclude held/claimed and require dispatch revalidation.',
                  [({**labels, 'kind': kind}, count) for kind, count in value['items'].items()])
            gauge('flow_state', 'Native coordinator state, not a count of waiting workers or CPU advancement.',
                  [({**labels, 'state': value['state']}, 1)])
            gauge('flow_state_code','Versioned presentation state code; original native state remains separate.',
                  [({**labels,'phase_schema':STATE_SCHEMA},PHASE_CODES.get(value['state'],13))])
    gauge('flow_rate_per_second', 'Shared household settled-receipt bytes per second or qualified ready arrivals; never configured/socket bandwidth.',
          [({**base,'component':component,'node':node,'unit':unit},rate)
           for (component,node),value in sorted(data.items()) if value['reason']=='fresh'
           for unit,rate in value.get('rates',{}).items()])
