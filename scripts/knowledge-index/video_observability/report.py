"""Read actual private queue/results and publish a separate node-exporter file."""
import argparse
from contextlib import closing
import json
import hashlib
import math
import re
from pathlib import Path
import shlex
import sqlite3
import subprocess
import tempfile
import time

try:
    from . import execution_metrics, flow_metrics, pipeline_metrics, source_policy_metrics
except ImportError:
    import execution_metrics
    import flow_metrics
    import pipeline_metrics
    import source_policy_metrics


METRIC_NAMES = ('knowledge_index_video_active_workers', 'knowledge_index_video_allocation', 'knowledge_index_video_canonical_status', 'knowledge_index_video_completed_by_backend', 'knowledge_index_video_desired_workers', 'knowledge_index_video_diagnostic_cpu_seconds', 'knowledge_index_video_diagnostic_end_timestamp_seconds', 'knowledge_index_video_diagnostic_items', 'knowledge_index_video_diagnostic_model_calls', 'knowledge_index_video_diagnostic_peak_rss_bytes', 'knowledge_index_video_diagnostic_scope_total', 'knowledge_index_video_diagnostic_wall_seconds', 'knowledge_index_video_eligible', 'knowledge_index_video_eta_available', 'knowledge_index_video_eta_reason', 'knowledge_index_video_evidence', 'knowledge_index_video_exporter_timestamp_seconds', 'knowledge_index_video_inventory_timestamp_seconds', 'knowledge_index_video_items', 'knowledge_index_video_progress_timestamp_seconds', 'knowledge_index_video_source_seconds', 'knowledge_index_video_trial_closed', 'knowledge_index_video_trial_cpu_active_workers', 'knowledge_index_video_trial_elapsed_seconds', 'knowledge_index_video_trial_guard_stop_timestamp_seconds', 'knowledge_index_video_trial_host_cpu_percent', 'knowledge_index_video_trial_host_sample_timestamp_seconds', 'knowledge_index_video_trial_initial_workers', 'knowledge_index_video_trial_items', 'knowledge_index_video_trial_last_durable_progress_timestamp_seconds', 'knowledge_index_video_trial_peak_rss_bytes', 'knowledge_index_video_trial_progress_timestamp_seconds', 'knowledge_index_video_trial_retained_partitions', 'knowledge_index_video_trial_scope_total', 'knowledge_index_video_trial_started_timestamp_seconds', 'knowledge_index_video_trial_stepdowns', 'knowledge_index_video_trial_unique_sources', 'knowledge_index_video_trial_verified_source_seconds', 'knowledge_index_video_tuning_available', 'knowledge_index_video_worker_state')

TIMING_METRICS = ('constraint_observation_available', 'closed_cycle_seconds', 'closed_cycle_outputs', 'closed_cycle_count', 'measured_window_seconds', 'measured_window_start_timestamp_seconds', 'measured_window_end_timestamp_seconds', 'eligible_remaining', 'excluded_remaining', 'conditional_seconds_remaining', 'measured_outputs_per_second', 'queue_asof_timestamp_seconds', 'coordination_idle_seconds', 'allowance_hard_end_timestamp_seconds', 'latest_dispatch_timestamp_seconds', 'renewal_review_timestamp_seconds', 'renewal_owner', 'source_budget_bytes', 'source_rate_limit_bytes_per_second', 'constraint_asof_timestamp_seconds')
METRIC_NAMES += tuple('knowledge_index_video_'+name for name in TIMING_METRICS)
METRIC_NAMES += pipeline_metrics.METRIC_NAMES + source_policy_metrics.METRIC_NAMES + flow_metrics.METRIC_NAMES
METRIC_NAMES += ('knowledge_index_video_queue_observation_available','knowledge_index_video_queue_observation_attempt_timestamp_seconds',)
METRIC_NAMES += ('knowledge_index_video_execution_attribution','knowledge_index_video_saved_outputs_per_second','knowledge_index_video_saved_output_rate_available')

OBSERVATION_CONFIG_KEYS = frozenset(('pipeline_observation','pipeline_feeder_progress',
                                    'source_policy_launch_agent','source_policy_observation','flow_preparation_progress','flow_preparation_registry'))


def observation_config(config: dict, path: Path | None = None) -> dict:
    """Keep reporter-owned bindings separate from the consumer-owned live pointer."""
    merged=dict(config)
    if path is not None:
        try:
            overlay=json.loads(Path(path).read_bytes())
            if not isinstance(overlay,dict) or set(overlay)-OBSERVATION_CONFIG_KEYS:
                raise ValueError('unexpected_observation_config')
            merged.update(overlay)
        except (OSError,ValueError,TypeError):
            merged['_observation_overlay_invalid']=True
    return merged


def remaining_strata(db):
    """Disjoint unfinished native rows, independent of observed process occupancy."""
    values={'short_bounded':0,'long_or_large':0,'metadata_unknown':0}
    excluded={'duration_only':0,'bytes_only':0,'both':0}
    for duration,size,count in db.execute("SELECT duration_ms,bytes,count(*) FROM jobs WHERE state IN ('blocked_source','pending','running') GROUP BY duration_ms,bytes"):
        if duration is None or size is None or duration<=0 or size<=0:values['metadata_unknown']+=count
        elif duration<=31000 and size<=67108864:values['short_bounded']+=count
        else:
            values['long_or_large']+=count
            excluded['both' if duration>31000 and size>67108864 else 'duration_only' if duration>31000 else 'bytes_only']+=count
    return {'remaining':values,'excluded':excluded,'asof':time.time()}


def cycle_measurement(config):
    """Read a digest-pinned closed measurement, never current process authority."""
    spec=config.get('cycle_measurement')
    if not spec:return None
    raw=Path(spec['path']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=spec['sha256']:raise ValueError('cycle_measurement_digest')
    value=json.loads(raw)
    phases=value['phases'];outputs=value['outputs']
    if set(phases)!={'staging_setup','compute_readback','adoption','end_to_end'} or set(outputs)!={'new','reused','withheld','failed'}:raise ValueError('cycle_measurement_fields')
    numbers=[*phases.values(),*outputs.values(),value['start'],value['end'],value['cycles']]
    if any(not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 for v in numbers):raise ValueError('cycle_measurement_number')
    if not value['end']>value['start'] or phases['end_to_end']<=0 or value['cycles']<1:raise ValueError('cycle_measurement_interval')
    if abs(sum(phases[k] for k in ('staging_setup','compute_readback','adoption'))-phases['end_to_end'])>.01 or phases['end_to_end']>value['end']-value['start']+.01:raise ValueError('cycle_measurement_partition')
    return value


def constraint_measurement(config):
    """Explicit actuator/resource-owner state; reading never renews an allowance."""
    if not config.get('constraint_state'):return None
    state=json.loads(Path(config['constraint_state']).read_text())
    ledger=json.loads(Path(state['ledger']).read_text())
    state['source_budget']={k:ledger[k+'_bytes'] for k in ('charged','reserved')}
    state['source_budget']['cap']=state.get('cap',ledger['cap'])
    if state['hard_end']!=ledger['hard_end']:raise ValueError('constraint_ledger_binding')
    # Lifetime accounting can exceed a historical first-activation ceiling.
    # It is not an admission decision under the later rolling-window policy.
    for value in state['source_budget'].values():
        if type(value) is not int or not 0<=value<2**64:raise ValueError('constraint_ledger_number')
    for key in ('hard_end','latest_dispatch','review_at','observed','administrative_idle_seconds','source_rate_limit'):
        value=state[key]
        if type(value) not in (int,float) or not math.isfinite(value) or value<0:raise ValueError('constraint_number')
    return state


def optional_constraints(config: dict) -> tuple[dict | None, str]:
    """A broken legacy limit receipt must not stop authoritative queue/ETA exports."""
    try:
        value=constraint_measurement(config)
        return value, 'historical_snapshot' if value is not None else 'not_configured'
    except (OSError,ValueError,KeyError,TypeError,OverflowError):
        return None,'invalid_legacy_receipt'


def render_timing(data,gauge,base):
    """Conditional short-profile projections; excluded work has no invented ETA."""
    remaining=data.get('strata');m=data.get('cycle_measurement');c=data.get('constraint_measurement')
    if remaining:
        gauge('eligible_remaining','Unfinished registered inputs by bounded profile; includes durable running claims.',[({**base,'stratum':k},v) for k,v in remaining['remaining'].items()])
        gauge('excluded_remaining','Disjoint breakdown of longer or larger inputs; subset of long_or_large.',[({**base,'reason':k},v) for k,v in remaining['excluded'].items()])
        gauge('queue_asof_timestamp_seconds','Coherent SQL remaining-work observation.',[(base,remaining['asof'])])
    if m:
        gauge('closed_cycle_seconds','Summed measured closed cycles; composite stages, no overlap in this producer.',[({**base,'phase':k},v) for k,v in m['phases'].items()])
        gauge('closed_cycle_outputs','Measured closed-cycle dispositions; useful new evidence separate from terminal work.',[({**base,'state':k},v) for k,v in m['outputs'].items()])
        gauge('closed_cycle_count','Number of measured closed compute cycles.',[(base,m['cycles'])])
        for name,key in (('measured_window_start_timestamp_seconds','start'),('measured_window_end_timestamp_seconds','end')):gauge(name,'Frozen measured-window boundary, not exporter heartbeat.',[(base,m[key])])
        durations={'active_cycles':m['phases']['end_to_end'],'elapsed_window':m['end']-m['start']}
        gauge('measured_window_seconds','Measured active cycles versus pause-inclusive window.',[({**base,'basis':k},v) for k,v in durations.items()])
        terminal=sum(m['outputs'][key] for key in ('new','withheld','failed'))
        rates=[];estimates=[]
        for basis,seconds in durations.items():
            rates.extend([({**base,'basis':basis,'objective':'new_evidence'},m['outputs']['new']/seconds),({**base,'basis':basis,'objective':'terminal_disposition'},terminal/seconds)])
            if remaining and terminal>0:estimates.append(({**base,'basis':basis,'objective':'terminal_disposition','stratum':'short_bounded'},remaining['remaining']['short_bounded']*seconds/terminal))
        gauge('measured_outputs_per_second','Historical observed rates; not promised future throughput.',rates)
        if data.get('whole_projection') is not None:
            estimates.append(({**base,'basis':'stratum_weighted','objective':'terminal_disposition','stratum':'whole_library'},data['whole_projection']))
        gauge('conditional_seconds_remaining','Conditional terminal-work scenario; whole-library long/large costs extrapolated from measured short baseline, not validated finish promise.',estimates)
    gauge('constraint_observation_available','Legacy first-activation receipt availability, not current source admission.',[({**base,'kind':'first_activation','reason':data.get('constraint_status','not_configured')},int(c is not None))])
    if c:
        gauge('coordination_idle_seconds','Recorded unrenewed administrative gap, not a measured hardware bottleneck.',[({**base,'reason':'expired_interval_no_handoff'},c['administrative_idle_seconds'])])
        for name,key in (('allowance_hard_end_timestamp_seconds','hard_end'),('latest_dispatch_timestamp_seconds','latest_dispatch'),('renewal_review_timestamp_seconds','review_at'),('constraint_asof_timestamp_seconds','observed')):gauge(name,'Historical first-activation coordination timestamp; not later standing-policy authority.',[(base,c[key])])
        gauge('renewal_owner','Assigned resource renewal reviewer.',[({**base,'owner':'photo_resource_owner'},1)])
        gauge('source_budget_bytes','Lifetime ledger reference and historical first-activation cap; not current rolling allowance.',[({**base,'kind':k},v) for k,v in c['source_budget'].items()])
        gauge('source_rate_limit_bytes_per_second','Admitted source stream ceiling; not measured source throughput.',[(base,c['source_rate_limit'])])


def verified_extent(progress_root,completed):
    """Independently bind completed extents to queue and immutable result payloads."""
    result_files=list(progress_root.glob('partition-*/result.json'))
    # Each completed result must bind the queued extent and retained source digest.
    queued={j['partition']:j for j in json.loads((progress_root/'queue.json').read_text())['partitions']}
    intervals={}
    for file in result_files:
        result=json.loads(file.read_text());job=queued[result['partition']]
        envelope=json.loads(Path(result['joints']['manifest']).read_text());payload=envelope['payload']
        digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
        if (digest!=envelope['sha256'] or payload['source_sha256']!=job['source_sha256'] or result['asset']!=job['asset'] or result['extent']!=job['extent']):raise ValueError('trial_result_binding')
        left,right=job['extent']
        if not left<right or any(not left<=s['time']<right for s in payload['samples']):raise ValueError('trial_interval_binding')
        intervals.setdefault(job['source_sha256'],[]).append((left,right))
    if len(result_files)!=completed:raise ValueError('trial_completion_snapshot_race')
    seconds=0.0
    for ranges in intervals.values():
        end=None
        for left,right in sorted(ranges):
            seconds+=max(0,right-max(left,end if end is not None else left));end=max(right,end if end is not None else right)
    return seconds


def queue_snapshot(config: dict) -> tuple:
    """One authoritative read transaction; only lock availability is isolated."""
    with closing(sqlite3.connect(Path(config['queue']).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        counts=dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
        execution=execution_metrics.read_counts(db,counts.get('complete',0),config.get('_execution_cache'))
        meta={k:json.loads(v) for k,v in db.execute('SELECT key,value FROM metadata')}
        n,duration=db.execute('SELECT count(*),sum(duration_ms)/1000.0 FROM jobs').fetchone()
        strata=remaining_strata(db) if config.get('cycle_measurement') else None
        whole=None
        if config.get('library_projection'):
            try:
                try:from .library_projection import remaining_seconds
                except ImportError:from library_projection import remaining_seconds
                whole=remaining_seconds(db,config['library_projection'])
            except (OSError,ValueError,KeyError,TypeError,ImportError):whole=None
    return counts,execution,meta,n,duration,strata,whole


def independent_snapshot(config: dict, reason: str) -> dict:
    """Keep native component observations alive when the queue read is locked."""
    queue_attempted=time.time();progress=None
    if config.get('household_progress'):
        path=Path(config['household_progress'])
        if path.exists():progress=json.loads(path.read_text())
    observed=time.time();active=None
    try:active=household_activity(progress,observed)
    except (KeyError,TypeError,ValueError):pass
    data={'queue_available':False,'queue_fault':reason,'observed':observed,
            'flow':flow_metrics.load(config,progress,observed,capture_clock=time.time),
            'pipeline_live':pipeline_metrics.live(config,progress,observed),
            'pipeline_observation':pipeline_metrics.load(config),
            'source_policy':source_policy_metrics.load(config),
            'active_workers':active,'worker_state':household_state(progress,active) if progress is not None else 'library_worker_observation_unavailable'}

    data['queue_attempted']=queue_attempted
    data['observed']=time.time()
    return data


def snapshot(config):
    """Keep queue scope, closed diagnostic work and evidence units separate."""
    try:
        counts,execution,meta,n,duration,strata,whole=queue_snapshot(config)
        queue_attempted=time.time()
    except sqlite3.OperationalError as error:
        code=getattr(error,'sqlite_errorcode',None)
        if code is None or code & 255 not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):raise
        return independent_snapshot(config,'queue_read_locked')
    if set(counts)-{'blocked_source','reused','withheld_metadata','running','complete','failed','pending'}:
        raise ValueError('unknown_queue_state')
    receipt=json.loads(Path(config['joint_receipt']).read_text())
    if receipt.get('state')!='complete' or not receipt.get('all_children_reaped'):
        raise ValueError('closed_diagnostic_receipt_required')
    jobs=receipt['completed']
    if len({r['asset'] for r in jobs})!=len(jobs):raise ValueError('duplicate_diagnostic_source')
    with closing(sqlite3.connect(Path(config['index']).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        observations,poses,known=db.execute('SELECT count(*),sum(pose),sum(wrist_speed IS NOT NULL) FROM observations').fetchone()
        samples=db.execute('SELECT sum(samples) FROM partitions').fetchone()[0]
        index_rows={a:(v,k,d) for a,v,k,d in db.execute('SELECT asset,source_version,evidence_key,payload_digest FROM partitions')}
        expected={}
        for job in jobs:
            envelope=json.loads(Path(job['manifest']).read_text());payload=envelope['payload']
            digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            if digest!=envelope['sha256'] or payload['source_sha256']!=job['source_sha256']:raise ValueError('diagnostic_source_binding')
            expected[job['asset']]=(job['source_sha256'],payload['key'],digest)
        if index_rows!=expected:raise ValueError('diagnostic_index_receipt_binding')
    ten=json.loads(Path(config['ten_progress']).read_text()) if config.get('ten_progress') else None
    previous=json.loads(Path(config['previous_trial_receipt']).read_text()) if config.get('previous_trial_receipt') else None
    extent=verified_extent(Path(config['ten_progress']).parent,ten['completed']) if ten else 0
    observed=time.time();active=None;progress=None;worker_state='library_worker_observation_unavailable'
    if config.get('household_progress'):
        progress_path=Path(config['household_progress'])
        progress=json.loads(progress_path.read_text()) if progress_path.exists() else None
        observed=time.time()
        try:
            active=household_activity(progress,observed)
            worker_state=household_state(progress,active)
        except (KeyError,TypeError,ValueError):
            active=None
    legacy_constraints,constraint_status=optional_constraints(config)
    data={'flow':flow_metrics.load(config,progress,observed,capture_clock=time.time),'execution_attribution':execution,'source_policy':source_policy_metrics.load(config),'constraint_status':constraint_status,'pipeline_observation':pipeline_metrics.load(config),'pipeline_live':pipeline_metrics.live(config,progress,observed),'whole_projection':whole,'strata':strata,'cycle_measurement':cycle_measurement(config),'constraint_measurement':legacy_constraints,'household_new':counts.get('complete',0),'trial_verified_seconds':extent,'ten':ten,'previous_trial':previous,'ten_root':str(Path(config['ten_progress']).parent) if ten else None,'observed':observed,'inventory_observed':meta['inventory_observed'],'queue_updated':meta['registered'],
            'counts':counts,'eligible':n,'source_seconds':duration,'worker_state':worker_state,
            'diagnostic_end':receipt['ended'],'diagnostic_wall':receipt['elapsed'],
            'diagnostic_new':sum(not r['reused'] for r in jobs),'diagnostic_reused':sum(r['reused'] for r in jobs),
            'diagnostic_cpu':receipt['aggregate_cpu_seconds'],'diagnostic_peak_rss':receipt['max_total_rss_bytes'],
            'samples':samples,'occurrences':observations,'supported_poses':poses,'motion_measured':known,
            'motion_unknown':observations-(known or 0),'model_calls':sum(r['model_calls'] for r in jobs),
            'video_decodes':0,'backend':'mac-cpu','active_workers':active,
            'scope':'household_library','current_access_ttl':meta['current_access_ttl_seconds']}

    data['queue_attempted']=queue_attempted
    data['observed']=time.time()
    return data


def household_state(progress,active):
    """Expose an actuator-recorded source hold without claiming live physical pressure."""
    if progress and progress.get('all_reaped'):
        return 'source_io_hold' if progress.get('hold_reason')=='source_io_guard' else 'closed_library_batch'
    return 'active_library_batch' if active is not None else 'library_worker_observation_unavailable'


def household_activity(progress, observed):
    """Closed owned processes are zero; missing/stale observations are unknown."""
    if progress is None:return None
    count=pipeline_metrics.observed_local_workers(progress)
    if progress.get('all_reaped'):return 0
    if not 0<=observed-progress['observed']<=30:return None
    return count


def render(data):
    """No private identifiers or paths are metric labels; unknown ETA stays absent."""
    lines=[];declared={}
    def gauge(name,help_text,rows):
        full='knowledge_index_video_'+name
        if full in declared and declared[full]!=help_text:raise ValueError('conflicting_metric_help')
        if full not in declared:
            lines.extend((f'# HELP {full} {help_text}',f'# TYPE {full} gauge'));declared[full]=help_text
        for labels,value in rows:
            if not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('nonfinite_metric')
            label=','.join(f'{k}={json.dumps(str(v))}' for k,v in sorted(labels.items()))
            lines.append(f'{full}{{{label}}} {value}')
    base={'scope':'household_library','stage':'temporal_evidence'}
    flow_metrics.render(data.get('flow',{}),gauge,base)
    render_timing(data,gauge,base)
    pipeline_metrics.render(data.get('pipeline_observation', {'reason':'not_configured'}),gauge,base)
    pipeline_metrics.render_live(data.get('pipeline_live', {}),gauge,base)
    source_policy_metrics.render(data.get('source_policy', {'reason':'not_configured'}),gauge,base)
    available=data.get('queue_available',True)
    gauge('queue_observation_available','Authoritative queue read availability; not an item count.',[({**base,'reason':'available' if available else data['queue_fault']},int(available))])
    gauge('queue_observation_attempt_timestamp_seconds','Queue read attempt completion, not last successful queue progress.',[(base,data.get('queue_attempted',data['observed']))])
    if not available:
        gauge('exporter_timestamp_seconds','Reporter observation time; queue availability is separate.',[(base,data['observed'])])
        if data['active_workers'] is not None:
            gauge('active_workers','Current observed video worker processes by scope.',[({**base,'backend':'mac-cpu'},data['active_workers'])])
        gauge('worker_state','Reported queue operating state.',[({**base,'state':data['worker_state']},1)])
        gauge('saved_output_rate_available','Native acceptance times are valid for the complete scope; unknown executors retain their own component.',[(base,0)])
        return '\n'.join(lines)+'\n'
    states=('blocked_source','reused','withheld_metadata','running','complete','failed','pending')
    # SQL claim state remains authoritative even when process occupancy is unknown.
    gauge('items','Registered video job dispositions; running is a durable claim, not process occupancy.',[({**base,'state':s},data['counts'].get(s,0)) for s in states])
    gauge('eligible','Authenticated inventory videos, not cricket album size.',[(base,data['eligible'])])
    gauge('source_seconds','Known metadata duration in seconds; unprobed unknown remains excluded.',[(base,data['source_seconds'])])
    gauge('inventory_timestamp_seconds','Native scope snapshot time, distinct from exporter heartbeat.',[(base,data['inventory_observed'])])
    gauge('progress_timestamp_seconds','Last durable queue registration/progress.',[(base,data['queue_updated'])])
    gauge('exporter_timestamp_seconds','Reporter observation time; queue availability is separate.',[(base,data['observed'])])
    if data['active_workers'] is not None:
        gauge('active_workers','Current observed video worker processes by scope.',[({**base,'backend':'mac-cpu'},data['active_workers'])])
    gauge('worker_state','Reported queue operating state.',[({**base,'state':data['worker_state']},1)])
    gauge('eta_available','No sustained representative rate/source allowance yet.',[(base,0)])
    gauge('eta_reason','Explicit reason no drain estimate is emitted.',[({**base,'reason':'source_route_not_scaled_no_sustained_rate'},1)])
    gauge('canonical_status','Private evidence has no canonical publication credit.',[({**base,'state':'not_published'},1)])
    diag={'scope':'five_match_videos','stage':'joint_diagnostic','backend':'mac-cpu'}
    gauge('diagnostic_items','Closed diagnostic outputs; reuse is separate from new work.',[({**diag,'state':state},value) for state,value in [('complete',data['diagnostic_new']),('reused',data['diagnostic_reused']),('failed',0),('withheld',0),('pending',0),('running',0)]])
    gauge('diagnostic_scope_total','Closed diagnostic registered videos.',[(diag,data['diagnostic_new']+data['diagnostic_reused'])])
    attribution=data.get('execution_attribution',{'counts':{'unknown':data.get('household_new',0)},'reason':'authority_unavailable'})
    gauge('completed_by_backend','Durable new results; excludes reuse, units remain stage-specific.',[(diag,data['diagnostic_new'])]+[({**base,'backend':backend},count) for backend,count in sorted(attribution['counts'].items())])
    gauge('execution_attribution','Accepted output executor binding availability; unknown remains in complete totals.',[({**base,'reason':attribution['reason']},int(attribution['reason'] in ('verified','empty_scope')))])
    gauge('saved_output_rate_available','Native acceptance times are valid for the complete scope; unknown executors retain their own component.',[(base,int(attribution.get('rate_available',False)))])
    gauge('saved_outputs_per_second','Current complete outputs in the original native 15-minute acceptance window; unknown executor separate, no attribution-backfill credit.',[({**base,'backend':backend,'basis':'accepted_window','window_seconds':str(attribution['window_seconds'])},count/attribution['window_seconds']) for backend,count in sorted(attribution.get('recent',{}).items())])
    gauge('diagnostic_wall_seconds','Closed diagnostic observed elapsed time.',[(diag,data['diagnostic_wall'])])
    gauge('diagnostic_cpu_seconds','Aggregate supervisor and descendants CPU time.',[(diag,data['diagnostic_cpu'])])
    gauge('diagnostic_peak_rss_bytes','Maximum sampled aggregate RSS.',[(diag,data['diagnostic_peak_rss'])])
    gauge('diagnostic_end_timestamp_seconds','End of closed run, not live worker heartbeat.',[(diag,data['diagnostic_end'])])
    gauge('diagnostic_model_calls','Actual cold calls in this closed run.',[(diag,data['model_calls'])])
    gauge('evidence','Retained units; do not sum these distinct denominators.',[({**diag,'unit':unit},data[key] or 0) for unit,key in [('sampled_frames','samples'),('person_occurrences','occurrences'),('unambiguous_poses','supported_poses'),('motion_measured_occurrences','motion_measured'),('motion_unknown_occurrences','motion_unknown')]])
    gauge('allocation','Current active extraction allocation; expired diagnostic reservations are not ongoing capacity.',[({**base,'backend':b,'kind':'active_worker'},data['active_workers'] if b=='mac-cpu' else 0) for b in ('mac-cpu','mac-metal','rtx3070') if b!='mac-cpu' or data['active_workers'] is not None])
    gauge('tuning_available','No qualifying before/after capacity comparison for this producer.',[(base,0)])
    ten=data.get('ten')
    if ten:
        scope={'scope':'cached_partition_trial','stage':'person_joint','backend':'mac-cpu'}
        workers=ten['workers'];fresh=0<=data['observed']-ten['observed']<=30
        active=sum(w['alive'] for w in workers)
        # Never turn stale active-worker data into an invented zero.
        if fresh or ten.get('all_reaped'):
            gauge('active_workers','Current observed video worker processes by scope.',[(scope,active)])
        gauge('desired_workers','User-requested starting worker contexts; not guaranteed cores.',[(scope,ten['desired_workers'])])
        gauge('trial_closed','All owned workers reaped; no active work in this trial.',[(scope,int(bool(ten.get('all_reaped'))))])
        gauge('trial_scope_total','Registered disjoint partitions, not unique videos.',[(scope,ten['partition_count'])])
        gauge('trial_items','Disjoint new-profile partitions; not unique videos.',[
            ({**scope,'state':'complete'},ten['completed']),
            *([({**scope,'state':'running'},active)] if fresh or ten.get('all_reaped') else []),
            ({**scope,'state':'stopped_or_failed'},sum(not w['alive'] and w['state']!='complete' for w in workers))])
        gauge('completed_by_backend','Durable new results; excludes reuse, units remain stage-specific.',[(scope,ten['completed'])])
        durable=[]
        progress_root=Path(data['ten_root'])
        for result in progress_root.glob('partition-*/result.json'):durable.append(result.stat().st_mtime)
        person_manifests=[]
        for manifest in progress_root.glob('partition-*/people/*.json'):
            envelope=json.loads(manifest.read_text())
            if 'payload' in envelope:
                if hashlib.sha256(json.dumps(envelope['payload'],sort_keys=True).encode()).hexdigest()!=envelope['sha256']:raise ValueError('person_manifest_digest')
                person_manifests.append(manifest);durable.append(manifest.stat().st_mtime)
        gauge('trial_retained_partitions','Independently envelope-verified person partitions, not completed joints.',[({**scope,'retained_stage':'person'},len({p.parent.parent for p in person_manifests}))])
        if durable:gauge('trial_last_durable_progress_timestamp_seconds','Newest saved person or joint result; distinct from supervisor polling.',[(scope,max(durable))])
        gauge('trial_unique_sources','Already-exposed source count; not new source coverage.',[(scope,ten['unique_video_sources'])])
        seconds=data['trial_verified_seconds']
        gauge('trial_verified_source_seconds','Union of requested extents with verified completed results; sampled processing, not semantic coverage.',[(scope,seconds)])
        gauge('trial_progress_timestamp_seconds','Owned process state readback time.',[(scope,ten['observed'])])
        gauge('trial_started_timestamp_seconds','Actual dispatch time.',[(scope,ten['started'])])
        gauge('trial_elapsed_seconds','Elapsed actual trial time; closed receipt freezes the value.',[(scope,ten.get('elapsed',ten['observed']-ten['started']))])
        gauge('trial_peak_rss_bytes','Peak sampled parent plus children RSS.',[(scope,ten['max_rss'])])
        gauge('trial_stepdowns','Only owned workers removed by resource guard.',[(scope,len(ten['stepdowns']))])
        if ten['samples']:
            sample=ten['samples'][-1]
            if fresh or ten.get('all_reaped'):
                gauge('trial_cpu_active_workers','Workers whose CPU time increased since previous sample.',[(scope,0 if ten.get('all_reaped') else sample['cpu_active_since_previous_sample'])])
            gauge('trial_host_cpu_percent','Last sampled total Mac CPU including peers; see sample timestamp.',[(scope,sample['cpu_busy_pct'])])
            gauge('trial_host_sample_timestamp_seconds','Timestamp of host CPU measurement.',[(scope,sample['at'])])
        previous=data.get('previous_trial')
        if previous:
            gauge('trial_initial_workers','First requested and dispatched worker count before guard-driven descent.',[(scope,previous['desired_workers'])])
            if previous.get('error'):
                gauge('trial_guard_stop_timestamp_seconds','Retained prior trial guard stop; not a new error on each export.',[({**scope,'reason':'memory_pressure'},previous['ended'])])
    return '\n'.join(lines)+'\n'


def publish(text,host):
    """Atomic distinct textfile, preserving every existing photo metric file."""
    receiver="""set -eu
cd /var/lib/prometheus/node-exporter
incoming=$(mktemp .video-temporal.XXXXXX)
trap 'rm -f "$incoming"' EXIT
cat > "$incoming"
test -s "$incoming"
chmod 0644 "$incoming"
mv -f "$incoming" knowledge_index_video_temporal.prom
"""
    inventory=Path(__file__).resolve().parents[3]/'proxmox/inventory.txt'
    address=re.findall(r'^([0-9.]+)\s+#\s*pumped-piglet\s*$',inventory.read_text(),re.M)
    if host!='root@pumped-piglet.maas' or len(address)!=1:raise ValueError('inventoried_metrics_host')
    subprocess.run(['ssh','-T','-o','HostName='+address[0],'-o','BatchMode=yes','-o','ConnectTimeout=8','--',host,'sh -c '+shlex.quote(receiver)],input=text,text=True,check=True,timeout=25)


def main():
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True)
    p.add_argument('--out',type=Path);p.add_argument('--ssh-host')
    p.add_argument('--observability-config',type=Path)
    p.add_argument('--execution-cache',type=Path,help='Reporter-owned disposable provenance validation cache; parent must exist')
    a=p.parse_args();config=observation_config(json.loads(a.config.read_text()),a.observability_config)
    config['_execution_cache']=a.execution_cache
    data=snapshot(config);text=render(data)
    if a.out:a.out.write_text(text)
    if a.ssh_host:publish(text,a.ssh_host)
    print(json.dumps({'eligible':data.get('eligible'),'counts':data.get('counts'),'diagnostic_new':data.get('diagnostic_new'),'observed':data['observed'],'queue_fault':data.get('queue_fault'),'execution_attribution':data.get('execution_attribution')}))

if __name__=='__main__':main()
