"""Project existing completed-video evidence; never decode or invoke a model.

Receipt bytes are checked against recorded digests and payload envelopes. Frame
files are checked for presence, not rehashed. Action candidates remain distinct
from semantic action labels. A valid empty result is not missing evidence.
"""
from collections import Counter
import argparse
import csv
import fcntl
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

VERSION = 5
COMPLETE = ('complete', 'reused')
STAGES_SQL = """SELECT t.asset,t.source_version,t.stage,t.profile,t.reference,t.digest,t.attempt
FROM temporal_stages t JOIN jobs j ON t.asset=j.asset AND t.source_version=j.source_version
WHERE j.state IN ('complete','reused') AND t.stage IN ('frames','joints')
ORDER BY t.asset,t.stage,t.profile"""


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def atomic(path, raw):
    path = Path(path)
    temporary = path.with_name(path.name + '.partial')
    with temporary.open('wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    descriptor = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def envelope(path, expected=None):
    raw = path.read_bytes()
    if expected and sha(raw) != expected:
        raise ValueError('recorded_manifest_digest_mismatch')
    doc = json.loads(raw)
    payload = doc['payload']
    if sha(json.dumps(payload, sort_keys=True).encode()) != doc['sha256']:
        raise ValueError('payload_digest_mismatch')
    if not isinstance(payload.get('samples'), list):
        raise ValueError('samples_missing')
    return payload, {'path': str(path), 'sha256': sha(raw),
                     'payload_sha256': doc['sha256']}


def stage_coverage(records, canonical=None, source_sha=None):
    """Validate exactly the selected stage; ambiguity remains visible."""
    result = {'state': 'missing', 'samples': 0, 'observations': 0,
              'supported_poses': 0, 'missing_files': 0, 'receipts': []}
    if canonical:
        selected = [r for r in records if r['reference'] == canonical]
        if not selected:
            return {**result, 'state': 'unbound_manifest', 'reference': canonical}, None
        records = selected
    if not records:
        return result, None
    if len(records) != 1:
        return {**result, 'state': 'ambiguous'}, None
    if not isinstance(records[0].get('digest'), str) or not re.fullmatch('[0-9a-f]{64}', records[0]['digest']):
        return {**result, 'state': 'unbound_manifest'}, None
    reference = Path(records[0]['reference'])
    if not reference.is_file():
        return {**result, 'state': 'missing_manifest', 'reference': str(reference), 'native_stage': records[0]}, None
    try:
        payload, proof = envelope(reference, records[0]['digest'])
        proof['native_stage'] = records[0]
        if source_sha and payload['source_sha256'] != source_sha:
            raise ValueError('stage_source_mismatch')
        samples = payload['samples']
        if len({s['id'] for s in samples}) != len(samples):
            raise ValueError('duplicate_samples')
        observations = payload.get('observations', [])
        sample_ids = {s['id'] for s in samples}
        if any(o['sample_id'] not in sample_ids for o in observations):
            raise ValueError('observation_sample_binding')
        missing = sum(not (reference.parent / s['file']).is_file() for s in samples)
        result.update(state='missing_frames' if missing else 'recorded', samples=len(samples),
                      observations=len(observations), missing_files=missing,
                      supported_poses=sum(bool(o.get('landmarks')) for o in observations),
                      receipts=[proof], source_sha256=payload['source_sha256'],
                      frame_verification='presence_only_expected_hashes_in_manifest')
        return result, payload
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {**result, 'state': 'invalid', 'error': type(error).__name__ + ':' + str(error)[:150]}, None


def action_coverage(manifest, payload):
    result = {'state': 'missing', 'candidates': 0, 'semantic_labels': None, 'receipts': []}
    if payload is None:
        return result
    key = payload['key']
    paths = sorted(Path(manifest).parent.glob(key + '-actions*.json'))
    if not paths:
        return result
    if len(paths) != 1:
        return {**result, 'state': 'ambiguous'}
    try:
        raw = paths[0].read_bytes()
        doc = json.loads(raw)
        if doc['evidence_key'] != key:
            raise ValueError('action_evidence_binding')
        observations = payload.get('observations', [])
        bindings = doc['bindings']
        if not isinstance(doc['actions'], list) or not isinstance(bindings, list) or not isinstance(doc.get('policy'), dict):
            raise ValueError('action_container')
        if len(bindings) != len(observations) or {b['occurrence'] for b in bindings} != {o['id'] for o in observations}:
            raise ValueError('action_occurrence_binding')
        if doc['policy'].get('version') not in ('whole-video-anonymous-wrist-v1', 'roi-wrist-v2', 'heterogeneous-temporal-anonymous-wrist-v1'):
            raise ValueError('unrecognized_action_semantics')
        tracks = {b['track_id'] for b in bindings}
        samples = {s['id'] for s in payload['samples']}
        for action in doc['actions']:
            if (not isinstance(action, dict) or action.get('predicate') != 'upper_body_motion_candidate'
                    or action.get('track_id') not in tracks or action.get('actor') != action.get('track_id')
                    or not isinstance(action.get('samples'), list) or not set(action['samples']) <= samples
                    or any(type(action.get(k)) not in (int, float) or not math.isfinite(action[k]) for k in ('start','end','anchor','score'))
                    or not 0 <= action['start'] <= action['anchor'] <= action['end']):
                raise ValueError('action_item_contract')
        result.update(state='recorded', candidates=len(doc['actions']),
                      semantics='anonymous_wrist_motion_candidates',
                      receipts=[{'path': str(paths[0]), 'sha256': sha(raw), 'policy': doc['policy']}])
    except (OSError, ValueError, KeyError, TypeError) as error:
        result.update(state='invalid', error=type(error).__name__ + ':' + str(error)[:150])
    return result


def inspect(job, stages):
    """Produce one durable row for the exact current completed source version."""
    grouped = {name: [s for s in stages if s['stage'] == name] for name in ('frames', 'joints')}
    joints, joint_payload = stage_coverage(grouped['joints'], job['evidence_manifest'])
    source_sha = joints.get('source_sha256')
    frames, _ = stage_coverage(grouped['frames'], source_sha=source_sha)
    if frames['state'] != 'recorded' and joints['state'] == 'recorded':
        # Accepted joints retain their own source-bound sampled JPEGs even when
        # an older full-rate extraction-stage path was not relocated. Describe
        # those actual retained frames, preserving the extraction-stage gap.
        frames = {**joints, 'via': 'accepted_joint_samples', 'extraction_stage': frames,
                  'observations': 0, 'supported_poses': 0}
    actions = action_coverage(job['evidence_manifest'], joint_payload)
    return {'asset': job['asset'], 'source_version': job['source_version'],
            'source': job['source'], 'filename': Path(job['source']).name,
            'native_state': job['state'], 'checked_at': time.time(),
            'frames': frames, 'joints': joints, 'actions': actions,
            'codec_keyframes': 'not_established_by_native_sampling',
            'semantic_actions': 'not_established_by_wrist_candidates'}


def scan(runtime, previous=None, external_directory=None):
    snapshot_at = time.time()
    old = {r['asset']: r for r in (previous or {}).get('videos', [])}
    with sqlite3.connect((runtime / 'queue.sqlite3').as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        jobs = [dict(r) for r in db.execute("SELECT asset,source_version,source,state,evidence_manifest FROM jobs WHERE state IN ('complete','reused') ORDER BY asset")]
        stages = [dict(r) for r in db.execute(STAGES_SQL)]
    by_asset = {}
    for stage in stages:
        by_asset.setdefault((stage['asset'], stage['source_version']), []).append(stage)
    from coverage_external import load, merge
    external = load(external_directory) if external_directory else {}
    rows = []
    for job in jobs:
        bound = by_asset.get((job['asset'], job['source_version']), [])
        prior = old.get(job['asset'], {})
        # Re-read and validate every receipt and referenced frame presence. File
        # size/mtime are not integrity or custody evidence.
        row = inspect(job, bound)
        row = merge(row, bound, external, job['evidence_manifest'])
        if {k:v for k,v in row.items() if k!='checked_at'} == {k:v for k,v in prior.items() if k!='checked_at'}:
            # The immutable content proof is unchanged; its original check time
            # remains true. The separate observation receipt binds this recheck.
            row = prior
        rows.append(row)
    with sqlite3.connect((runtime / 'queue.sqlite3').as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        current_jobs = [dict(r) for r in db.execute("SELECT asset,source_version,source,state,evidence_manifest FROM jobs WHERE state IN ('complete','reused') ORDER BY asset")]
        current_stages = [dict(r) for r in db.execute(STAGES_SQL)]
    if current_jobs != jobs or current_stages != stages:
        raise ValueError('native_coverage_snapshot_changed_retry')
    counts = {stage: dict(Counter(r[stage]['state'] for r in rows)) for stage in ('frames', 'joints', 'actions')}
    return {'version': VERSION, 'observed': time.time(), 'completed_videos': len(rows),
            'native_snapshot_at': snapshot_at,
            'validator_sha256': sha(Path(__file__).read_bytes()),
            'external_validator_sha256': sha(Path(__file__).with_name('coverage_external.py').read_bytes()),
            'counts': counts, 'videos': rows, 'model_calls': 0, 'video_decodes': 0,
            'scope': 'current_completed_and_reused_sources_only'}


def postgres(report, report_path, report_sha):
    """Use the installed host service; credentials never leave that host."""
    sys.path.insert(0, '/var/lib/household-video/coordinator-v1/pg-client/current')
    import psycopg
    from psycopg.types.json import Jsonb
    os.environ.setdefault('PGSERVICEFILE', '/etc/photo-enrichment/pg_service.conf')
    os.environ.setdefault('PGPASSFILE', '/etc/photo-enrichment/pgpass')
    with psycopg.connect(service='photo_pipeline', connect_timeout=10) as db:
        db.execute('CREATE SCHEMA IF NOT EXISTS household_video_coverage')
        db.execute('''CREATE TABLE IF NOT EXISTS household_video_coverage.runs (
            digest text PRIMARY KEY, observed double precision NOT NULL,
            report_path text NOT NULL, completed_videos integer NOT NULL, summary jsonb NOT NULL)''')
        db.execute('''CREATE TABLE IF NOT EXISTS household_video_coverage.videos (
            run_digest text NOT NULL REFERENCES household_video_coverage.runs(digest),
            asset text NOT NULL, source_version text NOT NULL, source text NOT NULL,
            frames text NOT NULL, joints text NOT NULL, actions text NOT NULL,
            evidence jsonb NOT NULL, PRIMARY KEY(run_digest,asset))''')
        existing = db.execute('SELECT count(*) FROM household_video_coverage.videos WHERE run_digest=%s', (report_sha,)).fetchone()[0]
        if existing == report['completed_videos']:
            return
        db.execute('INSERT INTO household_video_coverage.runs VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                   (report_sha, report['observed'], str(report_path), report['completed_videos'], Jsonb(report['counts'])))
        with db.cursor() as cursor:
            cursor.executemany('INSERT INTO household_video_coverage.videos VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
                               [(report_sha, r['asset'], r['source_version'], r['source'],
                                 r['frames']['state'], r['joints']['state'], r['actions']['state'], Jsonb(r)) for r in report['videos']])
        db.execute('''CREATE OR REPLACE VIEW household_video_coverage.current_videos AS
            SELECT v.* FROM household_video_coverage.videos v WHERE run_digest =
            (SELECT digest FROM household_video_coverage.runs ORDER BY observed DESC,digest DESC LIMIT 1)''')
        db.execute('GRANT USAGE ON SCHEMA household_video_coverage TO household_video_daft')
        db.execute('GRANT SELECT ON ALL TABLES IN SCHEMA household_video_coverage TO household_video_daft')
        actual = db.execute('SELECT count(*) FROM household_video_coverage.current_videos WHERE run_digest=%s', (report_sha,)).fetchone()[0]
        if actual != report['completed_videos']:
            raise ValueError('coverage_pg_readback')


def metrics(report):
    lines = ['# TYPE household_video_evidence_completed gauge',
             'household_video_evidence_completed ' + str(report['completed_videos']),
             'household_video_evidence_observed_timestamp_seconds ' + str(report['observed'])]
    for stage, counts in report['counts'].items():
        for state, count in sorted(counts.items()):
            lines.append(f'household_video_evidence_coverage{{stage="{stage}",state="{state}"}} {count}')
        positive = sum(r[stage]['state'] in ('recorded','recorded_on_mac') and
                       r[stage].get({'frames': 'samples', 'joints': 'supported_poses', 'actions': 'candidates'}[stage], 0) > 0
                       for r in report['videos'])
        lines.append(f'household_video_evidence_positive{{stage="{stage}"}} {positive}')
    for r in report['videos']:
        labels = dict(asset=r['asset'], video=r['filename'], frames=r['frames']['state'],
                      joints=r['joints']['state'], actions=r['actions']['state'],
                      frame_basis=r['frames'].get('via','native_frame_stage'),
                      custody='Mac snapshot' if any(r[s]['state']=='recorded_on_mac' for s in ('frames','joints','actions')) else 'Piglet')
        def label(value):
            return '"' + value.replace('\\', '\\\\').replace('\n', '\\n').replace('"', '\\"') + '"'
        encoded = ','.join(k + '=' + label(v) for k, v in labels.items())
        lines.append('household_video_evidence_asset_info{' + encoded + '} 1')
    external_times = [r[s]['external_checked_at'] for r in report['videos'] for s in ('frames','joints','actions') if r[s]['state']=='recorded_on_mac']
    if external_times:
        lines.append('household_video_evidence_mac_checked_timestamp_seconds ' + str(min(external_times)))
    return ('\n'.join(lines) + '\n').encode()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path('/var/lib/household-video/coordinator-v1'))
    parser.add_argument('--output', type=Path, default=Path('/var/lib/prometheus/node-exporter/household_video_evidence.prom'))
    parser.add_argument('--no-postgres', action='store_true')
    args = parser.parse_args()
    target = args.root / 'evidence-coverage'
    target.mkdir(exist_ok=True)
    with (target / 'writer.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        runtime = Path(json.loads((args.root / 'relocation/source-closed.json').read_bytes())['runtime'])
        current = target / 'current.json'
        prior = json.loads(current.read_bytes()) if current.exists() else None
        report = scan(runtime, prior, target / 'external')
        # Reuse an identical immutable generation; a later poll is not a new check.
        checked_at = report['observed']
        if prior and prior.get('version') == VERSION and report['videos'] == prior['videos']:
            report = prior
        raw = json.dumps(report, sort_keys=True).encode()
        digest = sha(raw)
        directory = target / digest
        directory.mkdir(exist_ok=True)
        path = directory / 'report.json'
        atomic(path, raw)
        if not args.no_postgres:
            postgres(report, path, digest)
        text = io.StringIO()
        fields = ['asset', 'filename', 'source', 'native_state', 'frames', 'joints', 'actions', 'frame_samples', 'joint_observations', 'supported_poses', 'action_candidates']
        writer = csv.DictWriter(text, fieldnames=fields)
        writer.writeheader()
        for r in report['videos']:
            writer.writerow({**{k: r[k] for k in fields[:4]}, **{s: r[s]['state'] for s in ('frames', 'joints', 'actions')},
                             'frame_samples': r['frames']['samples'], 'joint_observations': r['joints']['observations'],
                             'supported_poses': r['joints']['supported_poses'], 'action_candidates': r['actions']['candidates']})
        atomic(directory / 'videos.csv', text.getvalue().encode())
        atomic(current, raw)
        atomic(target / 'last-observation.json', json.dumps({'observed': checked_at,
            'report_sha256': digest, 'completed_videos': report['completed_videos'],
            'validator_sha256': sha(Path(__file__).read_bytes()),
            'validation': 'all_stage_digests_and_frame_presence_rechecked'}).encode())
        atomic(args.output, metrics({**report, 'observed': checked_at}))
        print(json.dumps({k: v for k, v in report.items() if k != 'videos'} | {'report': str(path), 'sha256': digest}), flush=True)


if __name__ == '__main__':
    main()
