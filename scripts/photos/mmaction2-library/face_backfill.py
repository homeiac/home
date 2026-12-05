"""Drain source-current retained frames through the existing Daft/Immich face service."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from publish_result import durable
from source_inputs import database, native_snapshot, prepare_source

BATCH = 12
OTEL_SITE = Path('/var/lib/household-video/coordinator-v1/mmaction2-library/face-otel-1.45.2')
METRICS = Path('/var/lib/prometheus/node-exporter/video_face_backfill.prom')
LINKS = """
    SELECT DISTINCT ON (f.asset,f.sample_id)
        f.asset,f.sample_id,f.observed,f.evidence,
        coalesce(f.evidence->'native'->>'state'='detected' AND (
            f.evidence->'recognition'->>'complete'='true'
            OR (jsonb_typeof(f.evidence->'native'->'faces')='array' AND NOT EXISTS (
                SELECT FROM jsonb_array_elements(f.evidence->'native'->'faces') face
                WHERE coalesce(face->>'person_id','')=''
            ))
        ),false) AS complete
    FROM household_video_native_face_frames f
    JOIN household_video_index.partition_data p ON p.asset=f.asset
        AND p.source_version=f.evidence->>'source_sha256'
    {restriction}
    ORDER BY f.asset,f.sample_id,f.observed DESC
"""


def observe(root: Path, inventory: int) -> list[tuple]:
    """Read current publications and export measured progress in frame units."""
    started = float((root/'started').read_text())
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        db.execute("SET LOCAL statement_timeout='30s'")
        inventory_rows = db.execute('''SELECT asset,array_agg(sample) FROM
            household_video_index.frame_data GROUP BY asset''').fetchall()
        linked = db.execute(LINKS.format(restriction='')).fetchall()
    now = time.time()
    members = {asset:set(samples) for asset,samples in inventory_rows}
    counts = {asset:[0,0,0] for asset in members}
    for asset,sample,observed,_,complete in linked:
        if complete and sample in members.get(asset, ()):
            totals = counts[asset]
            totals[0] += 1
            totals[1] += observed >= started
            totals[2] += observed >= max(started, now-900)
    rows = sorted(((asset,len(samples),*counts[asset]) for asset,samples in members.items()),
                  key=lambda row:(row[2]==0,row[1],row[0]))
    scope = sum(row[1] for row in rows)
    complete = sum(row[2] for row in rows)
    fresh = sum(row[3] for row in rows)
    recent = sum(row[4] for row in rows)
    recent_new_detections = sum(
        complete and sample in members.get(asset, ()) and observed >= max(started, now-900)
        and evidence.get('native', {}).get('upload_created',False)
        for asset,sample,observed,evidence,complete in linked
    )
    remaining = scope-complete
    held = sum((row[1]-row[2]) for row in rows if (root/'held'/row[0]).exists())
    totals = {'inventory_videos': inventory, 'videos_with_frames': len(rows),
              'scope_frames': scope, 'completed_frames': complete, 'saved_frames': fresh,
              'remaining_frames': remaining, 'held_frames': held,
              'observed_timestamp_seconds': now}
    labels = '{backend="Piglet Daft / Immich"}'
    lines = [f'video_face_backfill_{k}{labels} {v}' for k,v in totals.items()]
    if now-started >= 300 and recent >= 5:
        seconds = min(900, now-started)
        lines += [f'video_face_backfill_frames_per_minute{labels} {recent*60/seconds}']
        if remaining > held and recent_new_detections >= 5:
            lines += [f'video_face_backfill_eta_seconds{labels} {(remaining-held)*seconds/recent_new_detections}']
    backend_counts = {}
    for asset,sample,observed,evidence,complete in linked:
        if not complete or sample not in members.get(asset, ()) or observed < started:
            continue
        bridge = (evidence.get('native') or {}).get('bridge')
        if bridge not in ('piglet','still-fawn','pve'):
            continue
        counts = backend_counts.setdefault(bridge,[0,0])
        counts[0] += 1
        counts[1] += observed >= max(started,now-900)
    for bridge,(saved,recent_saved) in backend_counts.items():
        label = '{backend="'+bridge+'"}'
        lines.append(f'video_face_backfill_saved_by_bridge{label} {saved}')
        if now-started >= 300:
            lines.append(f'video_face_backfill_saved_per_minute_by_bridge{label} {recent_saved*60/min(900,now-started)}')
    if not remaining:
        lines += [f'video_face_backfill_eta_seconds{labels} 0']
    temporary = METRICS.with_suffix('.tmp')
    temporary.write_text('\n'.join(lines)+'\n')
    temporary.chmod(0o644)
    temporary.replace(METRICS)
    return rows


def process(root: Path, job: dict, stages: list[dict]) -> bool:
    """Resume bounded batches using source-bound PostgreSQL and Immich receipts."""
    source_key = hashlib.sha256(job['source_version'].encode()).hexdigest()[:16]
    receipt = prepare_source(job, stages, root/'inputs', 'native-face-backfill-v1', stage_frames=False)
    spec = json.loads((Path(receipt['directory'])/'input.json').read_bytes())
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        existing = db.execute(LINKS.format(restriction="WHERE f.asset=%s AND f.evidence->>'binding_digest'=%s"),
                              (job['asset'],spec['binding_digest'])).fetchall()
        members = dict(db.execute('''SELECT sample,frame_digest FROM
            household_video_index.frame_data WHERE asset=%s''',(job['asset'],)).fetchall())
    samples = spec['samples']
    manifest = {sample['id']:sample['sha256'] for sample in samples}
    if any(manifest.get(sample) != digest for sample,digest in members.items()):
        raise ValueError('retained_frame_membership_changed')
    by_sample = {sample:(None,False) for sample in members}
    for _,sample,_,evidence,complete in existing:
        if members.get(sample) == evidence.get('sample',{}).get('sha256') and sample in members:
            by_sample[sample] = (evidence,complete)
    for offset in range(0, len(samples), BATCH):
        indices = [i for i in range(offset, min(offset+BATCH,len(samples)))
                   if samples[i]['id'] in by_sample and not by_sample[samples[i]['id']][1]]
        if not indices:
            continue
        selection = hashlib.sha256(json.dumps(indices).encode()).hexdigest()[:16]
        folder = root/'runs'/job['asset']/source_key/spec['binding_digest']/selection
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        registry = folder/'faces'/(job['asset']+'.json')
        if not registry.exists():
            seed = [by_sample[samples[i]['id']][0]['native'] for i in indices
                    if by_sample[samples[i]['id']][0]]
            if seed:
                registry.parent.mkdir(exist_ok=True)
                durable(registry, {'asset':job['asset'], 'owner':job['owner'],
                                   'fingerprint':job['source_version'], 'frames':seed})
        durable(folder/'packet.json', {'input_receipt':receipt, 'indices':indices})
        with (folder/'run.log').open('a') as log:
            subprocess.run(['/var/lib/household-video-daft/venv/bin/python',
                            str(Path(__file__).with_name('native_faces.py')), str(folder)],
                           check=True, stdout=log, stderr=subprocess.STDOUT,
                           env={**os.environ, 'DAFT_RUNNER':'native', 'PYTHONPATH':str(OTEL_SITE)})
        value = json.loads((folder/'native-faces.json').read_bytes())
        return value['native_progress']['complete']
    return True


def main(library: Path) -> None:
    """Run as the existing face unit, using its existing single dispatcher lock."""
    os.umask(0o077)
    lock = (library/'face-dispatch.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    root = library/'face-backfill'
    (root/'held').mkdir(parents=True, exist_ok=True)
    if not (root/'started').exists():
        (root/'started').write_text(str(time.time()))
    while True:
        jobs, stages = native_snapshot()
        by_id = {job['asset']:job for job in jobs}
        for asset, scope, done, _, _ in observe(root, len(jobs)):
            if scope == done:
                continue
            hold = root/'held'/asset
            if hold.exists() and time.time()-hold.stat().st_mtime < 900:
                prior = json.loads(hold.read_text())
                stale_detection = prior['state']=='native_jobs_pending_or_failed' and prior.get('detection_retry_policy')!='native_terminal_v2'
                stale_membership = (prior.get('detail')=='retained_frame_membership_changed'
                                    and prior.get('membership_policy')!='indexed_subset')
                if not (stale_detection or stale_membership):
                    continue
            job = by_id.get(asset)
            try:
                if not job or job['state'] not in ('complete','reused'):
                    raise ValueError('native_source_not_ready')
                hold.unlink(missing_ok=True)
                if not process(root, job, stages[job['asset'],job['source_version']]):
                    durable(hold, {'state':'native_jobs_pending_or_failed','observed':time.time(),'detection_retry_policy':'native_terminal_v2'})
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                durable(hold, {'state':type(error).__name__,'detail':str(error)[:400],
                               'observed':time.time(),'membership_policy':'indexed_subset'})
                print(json.dumps({'state':type(error).__name__}), flush=True)
            break
        else:
            time.sleep(30)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
