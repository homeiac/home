"""Drain source-current retained frames through the existing Daft/Immich face service."""
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
import fcntl
import hashlib
from itertools import chain
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time
from threading import Event

from publish_result import durable
from source_inputs import database, native_snapshot, pooled_database, prepare_source

BATCH = 12
OBSERVER_PAGE = 48
OBSERVER_INTERVAL = 30
OTEL_SITE = Path('/var/lib/household-video/coordinator-v1/mmaction2-library/face-otel-1.45.2')
METRICS = Path('/var/lib/prometheus/node-exporter/video_face_backfill.prom')
FACE_COMPLETE = """
    coalesce(f.evidence->'native'->>'state'='detected' AND (
        f.evidence->'recognition'->>'complete'='true'
        OR NOT EXISTS (
            SELECT FROM jsonb_array_elements(
                CASE WHEN jsonb_typeof(f.evidence->'native'->'faces')='array'
                     THEN f.evidence->'native'->'faces' ELSE '[{}]'::jsonb END
            ) AS face WHERE coalesce(face->>'person_id','')=''
        )
    ),false)
"""
LINKS = """
    SELECT DISTINCT ON (f.asset,f.sample_id)
        f.asset,f.sample_id,f.observed,{projection},
        {complete} AS complete
    FROM household_video_native_face_frames f
    JOIN household_video_index.partition_data p ON p.asset=f.asset
        AND p.source_version=f.evidence->>'source_sha256'
    {restriction}
    ORDER BY f.asset,f.sample_id,f.observed DESC
"""

LEGACY_OBSERVER_LINKS = f"""
    SELECT p.asset,f.sample_id,f.observed,
           f.evidence->'native'->>'bridge',
           coalesce(f.evidence->'native'->>'upload_created'='true',false),
           {FACE_COMPLETE} AS complete
    FROM household_video_index.partition_data p
    CROSS JOIN LATERAL (
        SELECT DISTINCT ON (r.sample_id) r.sample_id,r.observed,r.evidence
        FROM public.household_video_native_face_frames r
        WHERE r.asset=p.asset AND r.evidence->>'source_sha256'=p.source_version
        ORDER BY r.sample_id,r.observed DESC,r.source_version DESC
    ) f
    WHERE p.asset=ANY(%s)
"""


OBSERVER_LINKS = """
    SELECT p.asset,f.sample_id,f.observed,f.bridge,f.upload_created,f.complete
    FROM household_video_index.partition_data p
    CROSS JOIN LATERAL (
        SELECT DISTINCT ON (r.sample_id)
               r.sample_id,r.observed,r.bridge,r.upload_created,r.complete
        FROM public.household_video_face_observer r
        WHERE r.asset=p.asset AND r.source_sha256=p.source_version
        ORDER BY r.sample_id,r.observed DESC,r.source_version DESC
    ) f
    WHERE p.asset=ANY(%s)
"""

OBSERVER_READY = """
    SELECT obj_description(to_regclass('public.household_video_face_observer'),'pg_class')
           = 'native-face-observer-projection-v1-ready'
"""


OBSERVER_PARTITIONS = 'SELECT asset FROM household_video_index.partition_data ORDER BY asset'
OBSERVER_INVENTORY = """
    SELECT asset,array_agg(sample ORDER BY sample)
    FROM household_video_index.frame_data
    WHERE asset=ANY(%s)
    GROUP BY asset
"""


def observer_page(db, query: str, assets: list[str]) -> list:
    """Split a timed-out page inside the same read-only database view."""
    try:
        with db.transaction():
            return db.execute(query,(assets,)).fetchall()
    except Exception as error:
        if getattr(error,'sqlstate',None)!='57014' or len(assets)<2:
            raise
    middle = len(assets)//2
    return observer_page(db,query,assets[:middle]) + observer_page(db,query,assets[middle:])


def read_observation() -> tuple[list, list]:
    """Read indexed inventory and face receipts in source-consistent pages."""
    inventory = []
    projected = []
    with database() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db.execute("SET LOCAL statement_timeout='20s'")
        ready = db.execute(OBSERVER_READY).fetchone()[0]
        links_query = OBSERVER_LINKS if ready else LEGACY_OBSERVER_LINKS
        # Every frame references a partition. Page the small parent table first
        # so all frame membership reads can use the existing (asset, sample) key.
        assets = [row[0] for row in db.execute(OBSERVER_PARTITIONS).fetchall()]
        for offset in range(0,len(assets),OBSERVER_PAGE):
            page = observer_page(db,OBSERVER_INVENTORY,assets[offset:offset+OBSERVER_PAGE])
            inventory.extend(page)
            if page:
                projected.extend(observer_page(db,links_query,[row[0] for row in page]))
    return inventory, projected


def observe(root: Path, inventory: int, slots: int = 1, active: int = 0) -> list[tuple]:
    """Export a single complete report, preserving the prior one on failure."""
    started = float((root/'started').read_text())
    inventory_rows, linked = read_observation()
    now = time.time()
    members = {asset:set(samples) for asset,samples in inventory_rows}
    counts = {asset:[0,0,0] for asset in members}
    for asset,sample,observed,_,_,complete in linked:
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
        and upload_created
        for asset,sample,observed,_,upload_created,complete in linked
    )
    remaining = scope-complete
    held = sum((row[1]-row[2]) for row in rows if (root/'held'/row[0]).exists())
    totals = {'inventory_videos': inventory, 'videos_with_frames': len(rows),
              'scope_frames': scope, 'completed_frames': complete, 'saved_frames': fresh,
              'remaining_frames': remaining, 'held_frames': held,
              'observed_timestamp_seconds': now, 'client_slots':slots, 'active_batches':active,
              'fresh_detections_recent':recent_new_detections}
    labels = '{backend="Piglet Daft / Immich"}'
    lines = [f'video_face_backfill_{k}{labels} {v}' for k,v in totals.items()]
    if now-started >= 300 and recent >= 5:
        seconds = min(900, now-started)
        lines += [f'video_face_backfill_frames_per_minute{labels} {recent*60/seconds}']
        if remaining > held and recent_new_detections >= 5:
            lines += [f'video_face_backfill_eta_seconds{labels} {(remaining-held)*seconds/recent_new_detections}']
    backend_counts = {}
    for asset,sample,observed,bridge,_,complete in linked:
        if not complete or sample not in members.get(asset, ()) or observed < started:
            continue
        if bridge not in ('piglet','still-fawn','pve','mac'):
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


def process(root: Path, job: dict, stages: list[dict]) -> str:
    """Resume bounded batches using source-bound PostgreSQL and Immich receipts."""
    source_key = hashlib.sha256(job['source_version'].encode()).hexdigest()[:16]
    receipt = prepare_source(job, stages, root/'inputs', 'native-face-backfill-v1', stage_frames=False)
    spec = json.loads((Path(receipt['directory'])/'input.json').read_bytes())
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        existing = db.execute(LINKS.format(projection='f.evidence',complete=FACE_COMPLETE,
                              restriction="WHERE f.asset=%s AND f.source_version=%s AND f.evidence->>'binding_digest'=%s"),
                              (job['asset'],job['source_version'],spec['binding_digest'])).fetchall()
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
        return 'saved' if value['native_progress']['complete'] else 'pending'
    return 'source_complete'


def retry_allowed(hold: Path, now: float) -> bool:
    """Let the existing per-source cooldown protect persistent failures."""
    try:
        elapsed = now-hold.stat().st_mtime
        if elapsed >= 900:
            return True
        prior = json.loads(hold.read_text())
    except FileNotFoundError:
        return True
    except (OSError,ValueError):
        return False
    if not isinstance(prior,dict) or 'state' not in prior:
        return False
    retry_seconds = 120 if prior['state'] in ('QueryCanceled','OperationalError','ConnectionTimeout','PoolTimeout') else 900
    if elapsed >= retry_seconds:
        return True
    stale_detection = (prior['state']=='native_jobs_pending_or_failed'
                       and prior.get('detection_retry_policy')!='native_terminal_v2')
    stale_membership = (prior.get('detail')=='retained_frame_membership_changed'
                        and prior.get('membership_policy')!='indexed_subset')
    return stale_detection or stale_membership


def attempt(root: Path, asset: str, job: dict | None, stages: list[dict]) -> bool:
    """Run exactly one batch for one source using its existing durable receipt."""
    hold = root/'held'/asset
    hold.unlink(missing_ok=True)
    try:
        if not job or job['state'] not in ('complete','reused'):
            raise ValueError('native_source_not_ready')
        outcome = process(root,job,stages)
        if outcome == 'pending':
            durable(hold, {'state':'native_jobs_pending_or_failed','observed':time.time(),
                           'detection_retry_policy':'native_terminal_v2'})
        return outcome == 'source_complete'
    except Exception as error:
        # Preserve a retry for this source without cancelling unrelated sources.
        detail = str(error) if isinstance(error, ValueError) else type(error).__name__
        durable(hold, {'state':type(error).__name__,'detail':detail[:250],
                       'observed':time.time(),'membership_policy':'indexed_subset'})
        print(json.dumps({'state':type(error).__name__}), flush=True)
        return False


def queue_assets(rows: list[tuple], full_batches: bool):
    """Keep serving short sources while favoring batches with useful parallel work."""
    pending = [row for row in rows if row[1] != row[2]]
    if not full_batches:
        yield from (row[0] for row in pending)
        return
    short = iter(pending)
    full = iter(sorted(pending,key=lambda row:(-min(BATCH,row[1]-row[2]),row[2]==0,row[0])))
    seen = set()
    for position in range(len(pending)):
        preferred, fallback = (short,full) if position % 4 == 0 else (full,short)
        for source in (preferred,fallback):
            asset = next((row[0] for row in source if row[0] not in seen),None)
            if asset is not None:
                seen.add(asset)
                yield asset
                break


def main(library: Path) -> None:
    """Fill bounded Daft slots while the single existing dispatcher owns the library."""
    os.umask(0o077)
    slots = int(os.environ.get('FACE_CLIENT_SLOTS','1'))
    if not 1 <= slots <= 12:
        raise ValueError('unsupported_face_client_slots')
    full_batches = os.environ.get('FACE_BATCH_ORDER') == 'full'
    stopping = Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    lock = (library/'face-dispatch.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    root = library/'face-backfill'
    (root/'held').mkdir(parents=True, exist_ok=True)
    if not (root/'started').exists():
        (root/'started').write_text(str(time.time()))

    with pooled_database():
        dispatch(root,slots,full_batches,stopping)


def completed_report(report: Future, fallback: list[tuple] | None) -> list[tuple] | None:
    """A failed report leaves the last good scheduling hint available."""
    try:
        return report.result()
    except Exception as error:
        print(json.dumps({'state':'observer_failed','error':type(error).__name__}),flush=True)
        return fallback


def dispatch(root: Path, slots: int, full_batches: bool, stopping: Event) -> None:
    """Run reporting independently. Each worker still verifies its source in PG."""
    active: dict[Future, str] = {}
    report = None
    rows = None
    jobs = {}
    stages = {}
    candidates = iter(())
    next_snapshot = next_report = 0.0
    no_work_until = {}
    with ThreadPoolExecutor(max_workers=slots) as pool, ThreadPoolExecutor(max_workers=1) as reporter:
        while not stopping.is_set():
            now = time.monotonic()
            for future in tuple(active):
                if not future.done():
                    continue
                asset = active.pop(future)
                try:
                    if future.result():
                        job = jobs.get(asset)
                        if job:
                            no_work_until[asset] = (job['source_version'],now+900)
                except Exception as error:
                    print(json.dumps({'state':'batch_result_failed','error':type(error).__name__}),flush=True)

            if now >= next_snapshot:
                next_snapshot = now+15
                try:
                    snapshot, stages = native_snapshot()
                    jobs = {job['asset']:job for job in snapshot}
                    if rows is None:
                        candidates = (job['asset'] for job in snapshot if job['state'] in ('complete','reused'))
                except (OSError,ValueError,sqlite3.Error) as error:
                    print(json.dumps({'state':'source_inventory_unavailable','error':type(error).__name__}),flush=True)

            if report is not None and report.done():
                updated = completed_report(report,rows)
                if updated is not rows:
                    rows = updated
                    candidates = queue_assets(rows,full_batches)
                elif rows is not None:
                    # Prefer the last verified ordering while also admitting new sources.
                    known = {row[0] for row in rows}
                    new = (job['asset'] for job in jobs.values()
                           if job['asset'] not in known and job['state'] in ('complete','reused'))
                    candidates = chain(queue_assets(rows,full_batches),new)
                report = None
                next_report = now+OBSERVER_INTERVAL
            if report is None and now >= next_report and jobs:
                report = reporter.submit(observe,root,len(jobs),slots,len(active))

            busy = set(active.values())
            while len(active) < slots and not stopping.is_set():
                asset = next(candidates,None)
                if asset is None:
                    break
                job = jobs.get(asset)
                if asset in busy or not job or not retry_allowed(root/'held'/asset,time.time()):
                    continue
                cached = no_work_until.get(asset)
                if cached and cached[0] == job['source_version'] and cached[1] > now:
                    continue
                active[pool.submit(attempt,root,asset,job,
                                   stages.get((asset,job['source_version']),[]))] = asset
                busy.add(asset)
            if active:
                wait(active,timeout=1,return_when=FIRST_COMPLETED)
            else:
                stopping.wait(1)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
