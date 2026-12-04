"""Publish reviewed-support MMAction2 evidence with the shared OpenLABEL revision writer."""
from collections import Counter
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

from contracts import pose_support, validate_samples
from openlabel_actions import ALBUM, build_scene
from source_inputs import database, native_snapshot


def pin(path: Path) -> str:
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def current_selection(db) -> None:
    """Keep history while selecting exactly one explicitly published result per asset."""
    db.execute('''CREATE TABLE IF NOT EXISTS household_video_action_current (
        asset text PRIMARY KEY, digest text NOT NULL REFERENCES household_video_action_results(digest))''')
    db.execute('''INSERT INTO household_video_action_current
        SELECT DISTINCT ON(asset) asset,digest FROM household_video_action_results
        ORDER BY asset,observed DESC,digest DESC ON CONFLICT(asset) DO NOTHING''')
    db.execute('''CREATE OR REPLACE VIEW household_video_current_actions AS
        SELECT r.* FROM household_video_action_current c
        JOIN household_video_action_results r ON r.digest=c.digest AND r.asset=c.asset
        JOIN household_video_index.partitions p ON p.asset=r.asset AND p.source_version=r.source_sha256
        JOIN household_video_index.provenance_data v ON v.asset=r.asset AND v.binding_digest=r.binding_digest''')


def durable(path: Path, value: dict) -> str:
    """Fsync an immutable artifact and its directory before acknowledging PG."""
    raw = json.dumps(value, sort_keys=True, allow_nan=False).encode()
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError('immutable_publication_changed')
    else:
        with path.open('xb') as target:
            target.write(raw); target.flush(); os.fsync(target.fileno())
    with path.open('rb') as target:
        os.fsync(target.fileno())
    descriptor = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return hashlib.sha256(raw).hexdigest()


def effective_result(raw: dict, spec: dict, native_faces: dict | None) -> dict:
    """Retain raw scores; omit unsupported windows and non-native face IDs from claims."""
    for name in ('asset', 'source_version', 'source_sha256', 'profile'):
        if raw[name] != spec[name]:
            raise ValueError('model_input_identity_'+name)
    validate_samples(spec['samples'], spec['source_sha256'])
    if raw['source_binding_digest'] != spec['binding_digest']:
        raise ValueError('model_binding_digest')
    observations = {row['id']: row for row in raw['observations']}
    if len(observations) != len(raw['observations']):
        raise ValueError('duplicate_observations')
    samples = {s['id']: s for s in spec['samples']}
    for row in observations.values():
        sample = samples[row['sample_id']]
        if any(row[k] != sample[k] for k in ('pts', 'time_base', 'origin_pts', 'source_sha256', 'geometry')):
            raise ValueError('observation_source_time_geometry')
        if not math.isclose(row['time'], sample['time'], abs_tol=1e-6):
            raise ValueError('observation_time')
    result = copy.deepcopy(raw)
    for window in result['windows']:
        rows = [observations[key] for key in window['observations']]
        if any(r['track'] != window['track'] for r in rows) or len({r['scene'] for r in rows}) != 1:
            raise ValueError('window_actor_or_scene_mismatch')
        if window['start'] != rows[0]['time'] or window['end'] != rows[-1]['time']:
            raise ValueError('window_interval')
        support = pose_support(rows)
        window['publication_pose_support'] = support
        if window['status'] == 'ready':
            if set(window.get('models', {})) != {'ntu60', 'ucf101'}:
                raise ValueError('missing_expected_model_head')
            for head, model in window['models'].items():
                labels = result['class_inventories'][head]['labels']
                if len(model['scores']) != len(labels) or any(not math.isfinite(v) for v in model['scores']):
                    raise ValueError('model_class_inventory')
            if not support['sufficient']:
                window['status'] = 'insufficient_pose_support'
                window['rejected_models'] = window.pop('models')
                window['review_reason'] = 'post_inference_admission_review; original raw scores preserved'
    result['staging_face_observations'] = len(result.pop('faces'))
    result['faces'] = []
    result['native_face_coverage'] = {'selected_frames': 0, 'total_frames': len(samples), 'status': 'pending'}
    if native_faces:
        if any(native_faces[k] != spec[k] for k in ('asset', 'source_version', 'source_sha256', 'profile', 'binding_digest')):
            raise ValueError('native_face_source_binding')
        if any(f['namespace'] != 'immich' for f in native_faces['faces']):
            raise ValueError('non_native_face_id')
        result['faces'] = native_faces['faces']
        result['native_face_coverage'] = {k: native_faces[k] for k in ('selected_frames', 'total_frames', 'native_progress', 'registry_sha256')}
    result['frame_inventory'] = [{'frame_index': i, 'sample_id': s['id'], 'pts': s['pts'],
        'time_base': s['time_base'], 'origin_pts': s['origin_pts'], 'frame_sha256': s['sha256'],
        'geometry': s['geometry']} for i, s in enumerate(spec['samples'])]
    result['publication_counts'] = {'windows': dict(Counter(w['status'] for w in result['windows'])),
        'raw_model_calls': sum(len(w.get('models', {})) for w in raw['windows']),
        'eligible_model_outputs': sum(len(w.get('models', {})) for w in result['windows']),
        'canonical_faces': len(result['faces']), 'observations': len(observations)}
    return result


def publish(run: Path, publication: Path, faces: Path | None, schema: Path) -> dict:
    """Validate current native bindings, save immutable evidence, publish and read back."""
    from openlabel_album import persist, validate_scenes
    receipt = json.loads((run/'result.json').read_bytes())
    raw_path = run/'model-result.json'
    if pin(raw_path) != receipt['model_result_sha256']:
        raise ValueError('raw_output_changed')
    input_path = Path(receipt['selected']['directory'])/'input.json'
    if pin(input_path) != receipt['selected']['input_sha256']:
        raise ValueError('source_input_changed')
    raw = json.loads(raw_path.read_bytes()); spec = json.loads(input_path.read_bytes())
    execution = json.loads((run/'execution.json').read_bytes())
    code_names = ('run_pipeline.py', 'contracts.py', 'daft_stage.py', 'source_inputs.py', 'run_canary.py')
    executed_files = {name: (run/'code'/name).read_text() for name in code_names}
    if hashlib.sha256(json.dumps(executed_files, sort_keys=True).encode()).hexdigest() != spec['profile']:
        raise ValueError('executed_profile_changed')
    for name, sha in execution['work']['code_sha256'].items():
        if pin(run/'code'/name) != sha:
            raise ValueError('executed_code_changed')
    if execution['work']['input_sha256'] != pin(input_path):
        raise ValueError('execution_input_changed')
    if raw['input_sha256'] != pin(input_path):
        raise ValueError('executed_input_changed')
    jobs, stages = native_snapshot()
    job = next(j for j in jobs if j['asset'] == spec['asset'])
    if job['source_version'] != spec['source_version'] or job['state'] not in ('complete', 'reused'):
        raise ValueError('current_native_source_changed')
    selected = [s for s in stages[job['asset'], job['source_version']] if s['reference'] == spec['manifest_path']]
    if len(selected) != 1 or selected[0]['digest'] != spec['manifest_sha256'] or pin(Path(spec['manifest_path'])) != spec['manifest_sha256']:
        raise ValueError('current_manifest_changed')
    effective = effective_result(raw, spec, json.loads(faces.read_bytes()) if faces else None)
    effective['raw_output_sha256'] = pin(raw_path)
    effective['publication_code'] = {p.name: pin(p) for p in Path(__file__).parent.glob('*.py')}
    scene = build_scene(effective)
    validate_scenes({spec['asset']: scene}, schema)
    publication.mkdir(parents=True, exist_ok=True)
    # Preserve exact original execution bytes and all reference bindings durably.
    for path in (raw_path, input_path, *list((run/'code').glob('*.py'))):
        with path.open('rb') as stream:
            os.fsync(stream.fileno())
        fd = os.open(path.parent, os.O_DIRECTORY)
        try: os.fsync(fd)
        finally: os.close(fd)
    output_sha = durable(publication/'effective-result.json', effective)
    scene_sha = durable(publication/'scene.json', scene)
    with database() as db:
        from psycopg.types.json import Jsonb
        db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))', ('mmaction-publish/'+spec['asset'],))
        current = db.execute('''SELECT p.source_version,v.binding_digest FROM household_video_index.partitions p
            JOIN household_video_index.provenance_data v USING(asset) WHERE p.asset=%s''', (spec['asset'],)).fetchone()
        if current != (spec['source_sha256'], spec['binding_digest']):
            raise ValueError('current_pg_source_changed')
        db.execute('''CREATE TABLE IF NOT EXISTS household_video_action_results (
            digest text PRIMARY KEY,asset text NOT NULL,source_version text NOT NULL,source_sha256 text NOT NULL,
            binding_digest text NOT NULL,profile text NOT NULL,raw_sha256 text NOT NULL,scene_digest text NOT NULL,
            evidence jsonb NOT NULL,observed double precision NOT NULL)''')
        scenes = persist(db, ALBUM, {spec['asset']: scene})
        if scenes != {spec['asset']: scene}:
            raise ValueError('shared_openlabel_readback_mismatch')
        db.execute('''INSERT INTO household_video_action_results VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT(digest) DO NOTHING''', (output_sha, spec['asset'], spec['source_version'], spec['source_sha256'],
            spec['binding_digest'], spec['profile'], pin(raw_path), scene_sha, Jsonb(effective), time.time()))
        actual = db.execute('SELECT evidence FROM household_video_action_results WHERE digest=%s', (output_sha,)).fetchone()
        if actual != (effective,):
            raise ValueError('action_pg_readback')
        current_selection(db)
        db.execute('''INSERT INTO household_video_action_current VALUES(%s,%s)
            ON CONFLICT(asset) DO UPDATE SET digest=excluded.digest''', (spec['asset'], output_sha))
        if db.execute('SELECT digest FROM household_video_current_actions WHERE asset=%s', (spec['asset'],)).fetchall() != [(output_sha,)]:
            raise ValueError('current_selection_readback')
    value = {'observed': time.time(), 'asset': spec['asset'], 'result_sha256': output_sha, 'scene_sha256': scene_sha,
        'raw_sha256': pin(raw_path), 'counts': effective['publication_counts'], 'openlabel_album': ALBUM,
        'native_face_coverage': effective['native_face_coverage'], 'schema_sha256': pin(schema),
        'readback': 'public.household_video_current_actions + public.openlabel_album_scene', 'native_claim_mutations': 0}
    if (publication/'readback.json').exists():
        previous = json.loads((publication/'readback.json').read_bytes())
        value['observed'] = previous['observed']
    durable(publication/'readback.json', value)
    return value


if __name__ == '__main__':
    p = Path(sys.argv[1]); packet = json.loads((p/'packet.json').read_bytes())
    try:
        result = publish(Path(packet['run']), p, Path(packet['faces']) if packet.get('faces') else None, p/'openlabel-schema.json')
        print(json.dumps(result), flush=True)
    except Exception as error:
        durable(p/'error.json', {'error': type(error).__name__, 'detail': str(error)[:1200], 'observed': time.time()})
        raise
