"""Publish new action evidence coverage and live stages over existing OTLP HTTP."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

from source_inputs import database
from runtime_archive import K, ready_worker


def snapshot(root: Path) -> dict:
    with database() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        states = dict(db.execute('SELECT status,count(*) FROM household_video_action_sources GROUP BY status').fetchall())
        records = db.execute('SELECT evidence,observed FROM household_video_current_actions').fetchall()
        oldest = db.execute("SELECT min(queued_at) FROM household_video_action_sources WHERE status='pending'").fetchone()[0]
        face_columns = db.execute("SELECT 1 FROM information_schema.columns WHERE table_name='household_video_action_sources' AND column_name='face_status'").fetchone()
        face_states = dict(db.execute('''SELECT CASE WHEN face_source_version=source_version THEN COALESCE(face_status,'pending') ELSE 'pending' END,count(*)
            FROM household_video_action_sources GROUP BY 1''').fetchall()) if face_columns else {'pending': sum(states.values())}
    now = time.time()
    for state in ('pending', 'running', 'evidence_persisted', 'failed', 'blocked_custody', 'blocked_binding',
                  'blocked_withheld_metadata', 'blocked_pending', 'blocked_running', 'blocked_failed', 'blocked_reused'):
        states.setdefault(state, 0)
    for state in ('pending', 'running', 'partial', 'complete', 'failed'): face_states.setdefault(state, 0)
    counts = Counter(); durations = defaultdict(list); workers = Counter()
    for result, observed in records:
        counts['action_evidence_persisted'] += 1
        counts['sample_extent_complete'] += int(result['coverage']['extent_complete'])
        face = result['native_face_coverage']
        face_complete = face['selected_frames'] == face['total_frames'] and face.get('native_progress', {}).get('complete', False)
        counts['native_faces_complete'] += int(face_complete)
        counts['pipeline_evidence_complete'] += int(face_complete and result['coverage']['extent_complete'])
        counts['native_face_frames'] += face['selected_frames'] if face.get('native_progress', {}).get('complete') else 0
        counts['frames'] += result['coverage']['samples']
        counts['native_faces'] += len(result['faces'])
        counts['eligible_model_outputs'] += result['publication_counts']['eligible_model_outputs']
        counts['published_last_hour'] += int(observed > now-3600)
        execution = result.get('daft_execution', {})
        workers[execution.get('worker', 'unknown')] += 1
        durations['queue_wait'].append(execution.get('queue_wait_seconds', 0))
        durations['pose_track'].append(result['timings']['pose_track_face_seconds'])
        for head in ('ntu60', 'ucf101'):
            durations[head].extend(w['models'][head]['seconds'] for w in result['windows'] if head in w.get('models', {}))
    for key in ('action_evidence_persisted', 'sample_extent_complete', 'native_faces_complete', 'pipeline_evidence_complete',
                'native_face_frames', 'frames', 'native_faces', 'eligible_model_outputs', 'published_last_hour'):
        counts.setdefault(key, 0)
    active = json.loads((root/'active.json').read_bytes()) if (root/'active.json').exists() else {'stage': 'not_started'}
    if active.get('run'):
        path = Path(active['run'])/'progress.json'
        if path.exists():
            active.update(json.loads(path.read_bytes()))
    activities = [active]
    if (root/'face-active.json').exists():
        face_active = json.loads((root/'face-active.json').read_bytes())
        if face_active.get('registry') and Path(face_active['registry']).exists():
            face_active['observed'] = max(face_active['observed'], Path(face_active['registry']).stat().st_mtime)
        activities.append(face_active)
    return {'observed': now, 'states': states, 'face_states': face_states, 'counts': dict(counts), 'workers': dict(workers),
            'stage_seconds': {k: {'sum': sum(v), 'count': len(v), 'mean': sum(v)/len(v)} for k, v in durations.items() if v},
            'oldest_pending_seconds': max(0, now-oldest) if oldest else 0, 'active': active, 'activities': activities}


def payload(value: dict, previous: dict | None = None) -> dict:
    metrics = []
    def gauge(name: str, amount: float, **labels):
        metrics.append({'name': 'household_mmaction_'+name, 'gauge': {'dataPoints': [{
            'timeUnixNano': str(time.time_ns()), 'asDouble': amount,
            'attributes': [{'key': k, 'value': {'stringValue': str(v)}} for k, v in labels.items()]}]}})
    gauge('observed_timestamp_seconds', value['observed'])
    gauge('export_errors', value.get('export_errors', 0))
    gauge('total', sum(value['states'].values()))
    for state, count in value['states'].items(): gauge('sources', count, state=state)
    for state, count in value.get('face_states', {}).items(): gauge('face_sources', count, state=state)
    for component, count in value['counts'].items(): gauge('coverage', count, component=component)
    for worker, count in value['workers'].items(): gauge('published', count, worker=worker, backend='cuda')
    for stage, duration in value['stage_seconds'].items(): gauge('stage_mean_seconds', duration['mean'], stage=stage)
    gauge('oldest_pending_seconds', value['oldest_pending_seconds'])
    def labels(active):
        return dict(stage=active.get('stage', 'unknown'), worker=active.get('worker', 'piglet-coordinator'),
                    backend=active.get('backend', 'cpu'), asset=active.get('asset', 'none'))
    current = {tuple(labels(a).items()) for a in value.get('activities', [value['active']])}
    if previous:
        for old in previous.get('activities', [previous['active']]):
            if tuple(labels(old).items()) not in current:
                gauge('worker_active', 0, **labels(old))
    for active in value.get('activities', [value['active']]):
        gauge('worker_active', int(active.get('stage') not in ('idle', 'not_started')), **labels(active))
        gauge('worker_observed_timestamp_seconds', active.get('observed', 0), **labels(active))
    return {'resourceMetrics': [{'resource': {'attributes': [{'key': 'service.name', 'value': {'stringValue': 'household-mmaction'}}]},
        'scopeMetrics': [{'scope': {'name': 'household.mmaction.evidence', 'version': '1'}, 'metrics': metrics}]}]}


def main(root: Path) -> None:
    previous = json.loads((root/'metrics.json').read_bytes()) if (root/'metrics.json').exists() else None
    errors = previous.get('export_errors', 0) if previous else 0
    while True:
        try:
            value = snapshot(root)
            value['export_errors'] = errors
            if previous:
                for state in previous['states']: value['states'].setdefault(state, 0)
            encoded = json.dumps(payload(value, previous)).encode()
            request = urllib.request.Request('https://photo-otel.app.home.panderosystems.com/v1/metrics',
                data=encoded, headers={'Content-Type': 'application/json'})
            try:
                with urllib.request.urlopen(request, timeout=15) as response:
                    if response.status != 200: raise ValueError('otlp_http_status')
                value['transport'] = 'existing_private_traefik_https'
            except (OSError, ValueError):
                pod = ready_worker()['metadata']['name']
                # Existing fallback route; credentials remain in their current owners.
                code = 'import sys,urllib.request; data=sys.stdin.buffer.read(); request=urllib.request.Request("http://photo-otel.monitoring.svc.cluster.local:4318/v1/metrics",data=data,headers={"Content-Type":"application/json"}); print(urllib.request.urlopen(request,timeout=15).status)'
                subprocess.run(K+['exec', '-i', pod, '-c', 'ray-worker', '--', 'python', '-c', code],
                               input=encoded, check=True, capture_output=True, timeout=35)
                value['transport'] = 'existing_worker_otlp_route'
            tmp = root/'metrics.partial'; tmp.write_text(json.dumps(value, sort_keys=True)); tmp.replace(root/'metrics.json')
            previous = value
        except Exception as error:
            errors += 1
            (root/'metrics-error.json').write_text(json.dumps({'observed': time.time(), 'type': type(error).__name__, 'detail': str(error)[:500]}))
            print(json.dumps({'observed': time.time(), 'error': type(error).__name__, 'detail': str(error)[:500]}), flush=True)
        time.sleep(30)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
