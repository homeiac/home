"""Adapt native source receipts to private model bundles; never claim native jobs."""
from collections import defaultdict
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import time

from contracts import digest, sample_time, validate_samples

STATE = Path('/var/lib/household-video/coordinator-v1')
_database_pool = None


def configure_database() -> None:
    """Load connection settings from the protected host configuration."""
    pg_client = str(STATE/'pg-client/current')
    if pg_client not in sys.path:
        sys.path.insert(0,pg_client)
    os.environ['PGSERVICEFILE'] = '/etc/photo-enrichment/pg_service.conf'
    os.environ['PGPASSFILE'] = '/etc/photo-enrichment/pgpass'


@contextmanager
def pooled_database():
    """Share bounded Psycopg connections across the face dispatcher threads."""
    global _database_pool
    configure_database()
    wheel = Path(__file__).with_name('psycopg_pool-3.3.0-py3-none-any.whl')
    if wheel.is_file() and str(wheel) not in sys.path:
        sys.path.insert(0,str(wheel))
    from psycopg_pool import ConnectionPool
    with ConnectionPool('service=photo_pipeline connect_timeout=10',min_size=1,max_size=3,
                        timeout=20,max_idle=60,max_lifetime=600,open=False) as pool:
        _database_pool = pool
        try:
            yield pool
        finally:
            _database_pool = None


def database():
    """Use the dispatcher pool when active, otherwise use a standalone connection."""
    if _database_pool is not None:
        return _database_pool.connection()
    configure_database()
    import psycopg
    return psycopg.connect(service='photo_pipeline', connect_timeout=10)


def native_snapshot() -> tuple[list[dict], dict]:
    """Include all states in the denominator and bind stages in one read transaction."""
    runtime = Path(json.loads((STATE/'relocation/source-closed.json').read_bytes())['runtime'])
    with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
        jobs = [dict(r) for r in db.execute('SELECT * FROM jobs ORDER BY asset')]
        stages = defaultdict(list)
        for row in db.execute("SELECT asset,source_version,reference,digest,profile FROM temporal_stages WHERE stage='joints'"):
            stages[row['asset'], row['source_version']].append(dict(row))
    return jobs, stages


def prepare_source(job: dict, stages: list[dict], root: Path, profile: str, *, stage_frames: bool = True) -> dict:
    """Require native manifest binding, full frame digests and current PG provenance."""
    if job['state'] not in ('complete', 'reused'):
        raise ValueError('native_'+job['state'])
    path = Path(job['evidence_manifest'] or '')
    if not path.is_file():
        raise ValueError('missing_manifest_custody')
    selected = [s for s in stages if s['reference'] == str(path)]
    if len(selected) != 1:
        raise ValueError('unbound_or_ambiguous_manifest')
    raw = path.read_bytes()
    manifest_sha = hashlib.sha256(raw).hexdigest()
    if manifest_sha != selected[0]['digest']:
        raise ValueError('native_stage_digest_mismatch')
    envelope = json.loads(raw)
    payload = envelope['payload']
    if digest(payload) != envelope['sha256']:
        raise ValueError('payload_digest_mismatch')
    source = payload['source_sha256']
    if job.get('source_content_sha256') and job['source_content_sha256'] != source:
        raise ValueError('native_source_digest_mismatch')
    samples = payload['samples']
    validate_samples(samples, source)
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        row = db.execute('''SELECT p.source_version,p.payload_digest,v.binding_digest
            FROM household_video_index.partitions p JOIN household_video_index.provenance_data v USING(asset)
            WHERE p.asset=%s''', (job['asset'],)).fetchone()
    if not row or row[:2] != (source, envelope['sha256']):
        raise ValueError('native_pg_binding_not_ready')
    sample_ids = {s['id'] for s in samples}
    observations = payload.get('observations', [])
    if any(o['sample_id'] not in sample_ids for o in observations):
        raise ValueError('observation_binding')
    target = root/(job['asset']+'-'+profile[:12]+'-'+manifest_sha[:12])
    target.mkdir(parents=True, exist_ok=True)
    (target/'frames').mkdir(exist_ok=True)
    normalized = []
    for i, sample in enumerate(samples):
        source_path = (path.parent/sample['file']).resolve()
        if not source_path.is_file():
            raise ValueError('missing_frame_custody')
        if not stage_frames:
            normalized.append({**sample, 'file': str(source_path), 'retained_path': str(source_path)})
            continue
        data = source_path.read_bytes()
        if hashlib.sha256(data).hexdigest() != sample['sha256']:
            raise ValueError('frame_digest_mismatch')
        name = f'frames/{i:08d}.jpg'
        destination = target/name
        if not destination.exists():
            destination.write_bytes(data)
        elif hashlib.sha256(destination.read_bytes()).hexdigest() != sample['sha256']:
            raise ValueError('staged_frame_changed')
        normalized.append({**sample, 'file': name, 'retained_path': str(source_path)})
    times = [float(sample_time(s)) for s in samples]
    gaps = [{'start': a, 'end': b} for a, b in zip(times, times[1:]) if b-a > .75]
    duration = job.get('duration_ms')
    coverage = {'basis': 'all_native_retained_samples', 'samples': len(samples),
                'first_seconds': times[0], 'last_seconds': times[-1], 'duration_ms': duration,
                'gaps_over_750ms': gaps, 'nominal_density': 'retained observations; no dense-frame claim',
                'extent_complete': bool(duration and times[0] <= .75 and duration/1000-times[-1] <= .75 and not gaps)}
    spec = {'version': 1, 'asset': job['asset'], 'source_version': job['source_version'],
            'source_sha256': source, 'manifest_sha256': manifest_sha, 'manifest_path': str(path),
            'binding_digest': row[2], 'profile': profile, 'samples': normalized,
            'observations': observations, 'coverage': coverage}
    data = json.dumps(spec, sort_keys=True, allow_nan=False).encode()
    if (target/'input.json').exists() and (target/'input.json').read_bytes() != data:
        raise ValueError('immutable_input_changed')
    (target/'input.json').write_bytes(data)
    return {'directory': str(target), 'input_sha256': hashlib.sha256(data).hexdigest(),
            'asset': job['asset'], 'frames': len(samples), 'source_sha256': source,
            'binding_digest': row[2], 'coverage': coverage}
