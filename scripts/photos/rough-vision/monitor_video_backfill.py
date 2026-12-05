"""Read finite backfill receipts and committed PostgreSQL outputs for Prometheus.

This observer never queues work or calls a model. Private identifiers stay in its
configuration/readback; metrics expose only bounded states, stages and backends.
"""
import argparse
from collections import Counter
import inspect
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from enrichment_server import connect
from enrichment_repository import SCHEMA


def receipt_snapshot(root: Path, manifest: dict) -> dict:
    """Read only the approved manifest's durable receipt files."""
    descriptions = {}
    resolved_at = {}
    last_progress = 0
    for row in manifest['description_candidates']:
        if not row['whole_video_saved'] or not row['scopes_without_gps_adapter']:
            continue
        folder = root/'descriptions'/row['asset']
        done = folder/'complete.json'
        if done.exists():
            value = json.loads(done.read_bytes())
            if value['asset'] != row['asset']:
                raise ValueError('receipt_owner')
            state = value['status']
            resolved_at[row['asset']] = done.stat().st_mtime
            last_progress = max(last_progress, done.stat().st_mtime)
        elif any(folder.glob('failure-*.json')):
            state = 'needs_review'
        elif folder.exists():
            state = 'in_progress'
        else:
            state = 'pending'
        descriptions[row['asset']] = state
    faces = Counter(scope_videos=len(manifest['face_candidates']), scope_frames=0,
                    repaired_frames=0, submitted_videos=0, synced_videos=0)
    for row in manifest['face_candidates']:
        folder = root/'faces'/row['asset']
        ids = set(row['frame_assets'])
        faces['scope_frames'] += len(ids)
        for name in ('readback.json', 'after-visibility.json'):
            path = folder/name
            if path.exists():
                value = json.loads(path.read_bytes())
                if value['asset'] != row['asset']:
                    raise ValueError('face_receipt_owner')
                faces['repaired_frames'] += len({f['id'] for f in value['frames']
                    if f['id'] in ids and f['visibility'] == 'timeline'})
                break
        jobs = folder/'recognition-jobs.json'
        if jobs.exists():
            queued = json.loads(jobs.read_bytes())
            faces['submitted_videos'] += not queued.get('error') and bool(queued.get('jobs'))
        synced = folder/'identity-sync.json'
        if synced.exists():
            faces['synced_videos'] += json.loads(synced.read_bytes()).get('detection_evidence_unchanged') is True
    return {'descriptions': descriptions, 'resolved_at': resolved_at,
            'faces': dict(faces), 'last_progress': last_progress}


def read_receipts(config: dict) -> dict:
    """Use the existing Kubernetes transport to the retained Piglet volume."""
    k = ['/var/lib/household-video/kubectl', '--kubeconfig',
         '/var/lib/household-video/kubeconfig', '--request-timeout=10s']
    pods = json.loads(subprocess.check_output(k+['get','pods','-n','claudecodeui',
        '-l','app=video-codex-agent','-o','json'], timeout=12))['items']
    pod = next(x['metadata']['name'] for x in pods if x['status']['phase']=='Running'
               and x['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu')
    code = ('import json,sys\nfrom pathlib import Path\nfrom collections import Counter\n'
            + inspect.getsource(receipt_snapshot)
            + '\np=json.load(sys.stdin);print(json.dumps(receipt_snapshot(Path(p["output"]),p["manifest"])))')
    return json.loads(subprocess.check_output(k+['exec','-i','-n','claudecodeui',pod,
        '-c','implementer','--','python3','-c',code], input=json.dumps(config).encode(), timeout=20))


def read_tasks(db, profile: str) -> list:
    """Count only source-current tasks with their actual execution/publication facts."""
    with db.transaction():
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db.execute("SET LOCAL statement_timeout='10s'")
        return db.execute(f'''SELECT t.asset,t.kind,t.status,
            coalesce(a.receipt->>'physical_host','unknown'),t.updated,t.deadline,
            coalesce(n.source_version=t.payload->>'source_sha256'
              AND b.binding_digest=t.payload->>'binding_digest',false),
            EXISTS(SELECT 1 FROM {SCHEMA}.model_results r
              WHERE r.run='general-'||t.id AND r.model='linked_generic_v1'),t.scope
            FROM {SCHEMA}.rough_tasks t
            LEFT JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
            LEFT JOIN household_video_index.partition_data n ON n.asset=t.asset
            LEFT JOIN household_video_index.provenance_data b ON b.asset=t.asset
            WHERE t.profile=%s AND t.kind IN ('general_chunk','general_video')''',
            (profile,)).fetchall()


def merge_preflights(receipts: dict, rows: list, now: float) -> dict:
    """Merge centrally saved GPS intake facts without counting a source twice."""
    for asset,status,updated,deadline,current,result in rows:
        if asset not in receipts['descriptions']:raise ValueError('preflight_outside_manifest')
        if not current or status in ('failed','withheld','reconciliation_required','superseded'):
            state='needs_review'
        elif status=='running' and (deadline or 0)<now:
            state='needs_review'
        elif status=='complete' and result and result['status']=='skipped_no_saved_location':
            state='skipped_no_saved_location'
            receipts['resolved_at'][asset]=updated
            receipts['last_progress']=max(receipts['last_progress'],updated)
        elif status=='complete' and result and result['status']=='prepared':state='in_progress'
        elif status=='pending':state='pending'
        elif status=='running':state='in_progress'
        else:state='needs_review'
        receipts['descriptions'][asset]=state
    return receipts


def read_preflights(db, profile: str) -> list:
    """Read fleet admission receipts from the existing attempt/task tables."""
    with db.transaction():
        db.execute('SET TRANSACTION READ ONLY')
        return db.execute(f'''SELECT t.asset,t.status,t.updated,t.deadline,
            coalesce(n.source_version=t.payload->>'source_sha256'
              AND b.binding_digest=t.payload->>'binding_digest',false),a.receipt->'backfill'
            FROM {SCHEMA}.rough_tasks t
            LEFT JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
            LEFT JOIN household_video_index.partition_data n ON n.asset=t.asset
            LEFT JOIN household_video_index.provenance_data b ON b.asset=t.asset
            WHERE t.profile=%s AND t.kind='general_backfill' ORDER BY t.updated''',(profile,)).fetchall()


def summarize(config: dict, receipts: dict, tasks: list, now: float) -> dict:
    """Keep skips, saved videos, chunks, held work and backend attribution distinct."""
    by_asset = {}
    for task in tasks:
        if task[0] not in receipts['descriptions']:
            raise ValueError('task_outside_manifest')
        by_asset.setdefault(task[0], []).append(task)
    states = Counter({s:0 for s in ('refreshed','skipped','pending','in_progress','needs_review')})
    resolved = {}
    for asset, receipt in receipts['descriptions'].items():
        rows = by_asset.get(asset, [])
        if any(not r[6] for r in rows):
            state = 'needs_review'
        elif any(r[1]=='general_video' and r[2]=='complete' and r[7] for r in rows):
            state = 'refreshed'
        elif any(r[2] in ('failed','withheld','reconciliation_required','superseded') or
                 (r[2]=='running' and (r[5] or 0)<now) for r in rows):
            state = 'needs_review'
        elif receipt == 'skipped_no_saved_location':
            state = 'skipped'
        elif receipt in ('complete','needs_review'):
            state = 'needs_review'  # A local complete marker is not database proof.
        elif rows or receipt == 'in_progress':
            state = 'in_progress'
        else:
            state = 'pending'
        states[state] += 1
        if state == 'refreshed':
            resolved[asset] = max(r[4] for r in rows if r[1]=='general_video' and r[2]=='complete' and r[7])
        elif state == 'skipped' and asset in receipts.get('resolved_at', {}):
            resolved[asset] = receipts['resolved_at'][asset]
    backends = {}
    known = {r[3] for r in tasks} | set(config.get('backends',[config['backend']]))
    for backend in sorted(known):
        for stage in ('general_video','general_chunk'):
            rows = [r for r in tasks if r[3]==backend and r[1]==stage]
            saved = {(r[0],r[8]):r for r in rows if r[2]=='complete' and r[6] and r[7]}
            backends[(backend,stage)] = {
                'saved':len(saved),
                'saved_per_minute':sum(now-900 < r[4] <= now for r in saved.values())/15,
                'active_claims':sum(r[2]=='running' and (r[5] or 0)>=now and r[6] for r in rows)}
    return {'up':True,'observed':now,'profile':config['profile'],
        'scope':len(receipts['descriptions']),'states':dict(states),'faces':receipts['faces'],
        'backends':[{'backend':b,'stage':s,**v} for (b,s),v in backends.items()],
        'eta':estimate_eta(states,list(resolved.values()),now),
        'last_progress':max([receipts['last_progress']]+[r[4] for r in tasks if r[2]=='complete' and r[6] and r[7]])}


def estimate_eta(states: dict, resolved_at: list[float], now: float) -> dict:
    """Estimate runnable candidate resolution, keeping held work explicit."""
    remaining = states['pending'] + states['in_progress']
    held = states['needs_review']
    valid = [t for t in resolved_at if 0 < t <= now]
    recent = sum(now-900 < t for t in valid)
    value = {'seconds':None,'reason':'Warming up','window_seconds':900,
             'recent_resolved':recent,'remaining':remaining,'held':held,
             'total_remaining':remaining+held,'scope':'runnable_candidates'}
    if remaining == 0:
        value.update(seconds=0,reason='Queue drained · held remain' if held else 'Complete')
    elif not recent:
        value['reason']='No recent progress'
    elif recent >= 5 and now-min(valid) >= 300:
        value.update(seconds=remaining*900/recent,
                     reason='Runnable queue · held excluded' if held else 'Estimated · recent pace')
    return value


def metrics(report: dict) -> str:
    """Expose bounded aggregate labels; a failed read emits no healthy counters."""
    lines=[]
    def emit(name, value, **labels):
        labels={'profile':report['profile'], **labels}
        pairs=','.join(f'{k}={prometheus_label(v)}' for k,v in sorted(labels.items()))
        lines.append(f'video_backfill_{name}{{{pairs}}} {value}')
    emit('up',int(report['up']));emit('observed_timestamp_seconds',report['observed'])
    if report['up']:
        eta=report['eta']
        emit('eta_seconds',eta['seconds'] if eta['seconds'] is not None else 'NaN',reason=eta['reason'])
        emit('scope',report['scope'])
        emit('last_progress_timestamp_seconds',report['last_progress'])
        for state,value in report['states'].items():emit('videos',value,state=state)
        for name,value in report['faces'].items():emit('face_'+name,value)
        for row in report['backends']:
            for name in ('saved','saved_per_minute','active_claims'):
                emit(name,row[name],backend=row['backend'],stage=row['stage'])
    return '\n'.join(lines)+'\n'


def prometheus_label(value: object) -> str:
    """Preserve UTF-8; Prometheus labels accept only slash, quote and LF escapes.

    JSON's ASCII Unicode escapes are not valid Prometheus text-format escapes.
    https://prometheus.io/docs/instrumenting/exposition_formats/#text-format-details
    """
    return '"'+str(value).replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')+'"'


def atomic(path: Path, raw: bytes) -> None:
    """Publish complete observer files atomically; private reports remain private."""
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.backfill-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        os.chmod(name,0o644 if path.suffix=='.prom' else 0o600)
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('config','output','report'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();config=json.loads(args.config.read_bytes())
    now=time.time()
    try:
        receipts=read_receipts(config)
        with connect() as db:
            tasks=read_tasks(db,config['profile'])
            receipts=merge_preflights(receipts,read_preflights(db,config['profile']),time.time())
        report=summarize(config,receipts,tasks,time.time())
    except Exception as exc:
        report={'up':False,'observed':now,'profile':config['profile'],'error':type(exc).__name__}
    atomic(args.report,json.dumps(report,sort_keys=True).encode())
    atomic(args.output,metrics(report).encode())
    print(json.dumps(report))


if __name__=='__main__':main()
