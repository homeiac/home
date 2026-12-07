"""Small Daft pass through the existing Immich-native archived-frame adapter."""
import base64
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import time

import daft
from contracts import face_link
from source_inputs import database, native_snapshot


def fsync_json(path: Path, value: dict) -> str:
    raw = json.dumps(value, sort_keys=True, allow_nan=False).encode()
    temporary = path.with_suffix('.partial')
    with temporary.open('wb') as out:
        out.write(raw); out.flush(); __import__('os').fsync(out.fileno())
    temporary.replace(path)
    fd = __import__('os').open(path.parent, __import__('os').O_DIRECTORY)
    try:
        __import__('os').fsync(fd)
    finally:
        __import__('os').close(fd)
    return hashlib.sha256(raw).hexdigest()


@daft.func(return_dtype=daft.DataType.string())
def native_face_pass(packet_json: str) -> str:
    """Let Immich issue IDs; the existing adapter owns upload and native readback."""
    packet = json.loads(packet_json)
    clock = trace_clock(Path(packet['folder'])) if packet.get('trace') else None
    phase = clock.span if clock else nullcontext
    parent = clock.span('daft.immich_face_pass', carrier=packet['trace']) if clock else nullcontext()
    with parent:
        return perform_native_face_pass(packet, phase)


def trace_clock(root: Path):
    """Use the same spans and durable delivery journal as the video workers."""
    from rollout_telemetry import Telemetry
    return Telemetry(root, 'face-backfill', 'piglet-daft-immich',
                     service='household-video-face-backfill',
                     workload='video-face-backfill', run='retained-frames-v1')


def perform_native_face_pass(packet: dict, phase) -> str:
    """Time externally observable Immich calls and preserve native result IDs."""
    from cricket import immich_frames
    from cricket.face_context import normalize
    original_normalize=immich_frames.normalize
    immich_frames.normalize=lambda faces:normalize(faces,preserve_native_geometry=True)
    original_kubectl = immich_frames.kubectl
    immich_frames.kubectl = lambda deployment: [
        '/var/lib/household-video/kubectl', '--kubeconfig', '/var/lib/household-video/kubeconfig',
        '-n', 'immich-pilot', 'exec', '-i', 'deploy/'+deployment, '--']
    original_request = immich_frames.request
    def request_with_retry(request):
        for attempt in range(3):
            try:
                return original_request(request)
            except (RuntimeError, __import__('subprocess').TimeoutExpired) as error:
                if str(error) != 'Immich frame bridge failed' and not isinstance(error, __import__('subprocess').TimeoutExpired):
                    raise
                if attempt == 2:
                    raise
                time.sleep(5*(attempt+1))
    immich_frames.request = request_with_retry
    # Current Immich separates personGroupId; the API remains authoritative.
    try:
        asset, prepared, folder = packet['asset'], packet['prepared'], Path(packet['folder'])
        backfill = packet.get('recognition', False)
        nodes = tuple(os.environ.get('FACE_BRIDGES','piglet').split(','))
        shard = int(hashlib.sha256(asset['id'].encode()).hexdigest()[:8],16) % len(nodes)
        # Route a whole batch to one node. Concurrent source batches, rather
        # than one Node process per bridge per batch, create the parallelism.
        bridge_node = nodes[shard]
        def distributed_bridge(packets: list[dict]) -> list[dict]:
            with phase('daft.dispatch_immich_client_batch', **{'face.bridge':bridge_node}) as span:
                from face_bridge_fleet import exchange
                replies = exchange(packets)
                if replies is None:
                    return immich_frames.distribute_requests(packets,(bridge_node,))
                if span is not None:
                    span.set_attribute('face.bridge', replies[0]['bridge'])
                return replies
        bridge = distributed_bridge if backfill else None
        result = immich_frames.synchronize(asset, prepared, folder, reuse_detection=backfill, phase=phase, bridge=bridge)
        if backfill:
            from face_recognition_jobs import run_jobs
            path = folder/'faces'/(asset['id']+'.json')
            registry = json.loads(path.read_bytes())
        if backfill and result['pending']:
            missing = [r for r in registry['frames'] if r['state']!='detected']
            allow_fallback = packet.get('poll',0) >= 2
            pending = sorted({r['frame_asset'] for r in missing
                              if allow_fallback or not r.get('upload_created')})
            with phase('immich.submit_or_read_detection_jobs'):
                result['detection'] = run_jobs(pending, immich_frames.kubectl, 'detection')
                result['detection']['waiting_for_native_upload_chain'] = len(missing)-len(pending)
        if backfill and result['complete']:
            ids = sorted({f['face_id'] for r in registry['frames'] for f in r['faces'] if not f['person_id']})
            with phase('immich.submit_or_read_recognition_jobs'):
                recognition = run_jobs(ids, immich_frames.kubectl, 'recognition')
            result['recognition'] = recognition
            result['complete'] = recognition['complete']
            if recognition['complete'] and ids:
                immich_frames.synchronize(asset, prepared, folder, reuse_detection=True, phase=phase, bridge=bridge)

    finally:
        immich_frames.request = original_request
        immich_frames.normalize = original_normalize
        immich_frames.kubectl = original_kubectl
    return json.dumps({**result, 'observed': time.time(), 'daft': daft.__version__, 'worker': socket.gethostname()})


def main(root: Path) -> None:
    packet = json.loads((root/'packet.json').read_bytes())
    if 'canary_root' in packet:
        run_batch(root, packet, None)
        return
    clock = trace_clock(root)
    try:
        with clock.span('face.backfill_batch') as span:
            fsync_json(root/'trace.json', {'trace_id':format(span.get_span_context().trace_id,'032x')})
            run_batch(root, packet, clock)
    finally:
        fsync_json(root/'trace-delivery.json', clock.flush())


def run_batch(root: Path, packet: dict, clock) -> None:
    """Bind retained pixels, wait for Immich, then publish the exact sample results."""
    phase = clock.span if clock else nullcontext
    run = Path(packet['canary_root']) if 'canary_root' in packet else None
    with phase('face.prepare_retained_frames'):
        input_receipt = json.loads((run/'input-receipt.json').read_bytes()) if run else packet['input_receipt']
        bundle = Path(input_receipt['directory'])
        spec = json.loads((bundle/'input.json').read_bytes())
        jobs, stages = native_snapshot()
        job = next(j for j in jobs if j['asset'] == spec['asset'])
        if job['source_version'] != spec['source_version']:
            raise ValueError('source_changed')
        asset = {'id': job['asset'], 'owner': job['owner'], 'fingerprint': job['source_version'], 'kind': 'video'}
        # Small requested pass; every unselected frame remains explicitly pending.
        indices = list(range(len(spec['samples']))) if packet.get('all_retained_frames') else sorted({0, len(spec['samples'])//2, len(spec['samples'])-1})
        selected = [spec['samples'][i] for i in packet.get('indices', indices)]
        images = []
        for sample in selected:
            raw = (bundle/sample['file']).read_bytes()
            if hashlib.sha256(raw).hexdigest() != sample['sha256']:
                raise ValueError('face_frame_digest')
            images.append(base64.b64encode(raw).decode())
        prepared = {'windows': [{'positions': [s['time'] for s in selected], 'frames': images}]}
        request = {'asset': asset, 'prepared': prepared, 'folder': str(root), 'recognition': run is None}
        fsync_json(root/'input-binding.json', {'asset': asset, 'samples': selected, 'source_input_sha256': input_receipt['input_sha256']})
    if clock:
        request['trace'] = clock.carrier()
    # Upstream native adapter is checkpointed; repeat polls reuse frame assets.
    polls = 30 if run else (8 if os.environ.get('FACE_BATCH_ORDER') == 'full' else 3)
    for attempt in range(polls):
        request['poll'] = attempt
        frame = daft.from_pylist([{'packet': json.dumps(request)}])
        value = json.loads(frame.select(native_face_pass(frame['packet']).alias('receipt')).to_arrow().to_pylist()[0]['receipt'])
        fsync_json(root/'progress.json', value)
        if value['complete']:
            break
        if attempt + 1 < polls:
            wait = 'immich.wait_for_detection' if value['pending'] else 'immich.wait_for_recognition'
            with phase(wait):
                time.sleep(10)
    registry_path = root/'faces'/(job['asset']+'.json')
    registry = json.loads(registry_path.read_bytes())
    observations = json.loads((run/'model-result.json').read_bytes())['observations'] if run else []
    native = []
    for frame in registry['frames']:
        sample = next(s for s in selected if s['time'] == frame['timestamp'])
        if [frame['image_width'], frame['image_height']] != sample['geometry']['output']:
            raise ValueError('native_face_geometry')
        for face in frame['faces']:
            x, y, w, h = face['face_box']; width, height = sample['geometry']['output']
            item = {'namespace': 'immich', 'face_id': face['face_id'], 'person_id': face['person_id'],
                    'sample_id': sample['id'], 'pts': sample['pts'], 'time_base': sample['time_base'],
                    'origin_pts': sample['origin_pts'], 'time': sample['time'], 'source_sha256': spec['source_sha256'],
                    'geometry': sample['geometry'], 'frame_sha256': sample['sha256'],
                    'frame_asset': frame['frame_asset'], 'box': face.get('native_box_pixels',[x*width,y*height,(x+w)*width,(y+h)*height]),
                    'native_image_extent':face.get('native_image_extent',[width,height]),
                    'geometry_status':face.get('geometry_status','in_bounds'),
                    'score': None, 'confidence_status': 'not_exposed_by_native_api',
                    'identity_status': 'native_person_reference' if face['person_id'] else 'unresolved',
                    'provenance': {'registry_sha256': hashlib.sha256(registry_path.read_bytes()).hexdigest(),
                                   'frame_key': frame['key'], 'native_state': frame['state']}}
            if item['native_image_extent']!=[width,height]:raise ValueError('native_face_extent_mismatch')
            item['body_link'] = face_link(item, observations if item['geometry_status']=='in_bounds' else [])
            if item['geometry_status']!='in_bounds':item['body_link'].update(status='unlinked_invalid_native_geometry',reason='native_box_out_of_bounds; original coordinates retained')
            native.append(item)
    receipt = {'asset': spec['asset'], 'source_version': spec['source_version'], 'source_sha256': spec['source_sha256'],
               'profile': spec['profile'], 'binding_digest': spec['binding_digest'], 'faces': native,
               'selected_frames': len(selected), 'total_frames': len(spec['samples']), 'native_progress': value,
               'finished': time.time(), 'registry_sha256': hashlib.sha256(registry_path.read_bytes()).hexdigest(),
               'canonical_namespace': 'immich', 'new_pose_or_action_calls': 0}
    pin = fsync_json(root/'native-faces.json', receipt)
    latest_jobs, _ = native_snapshot()
    latest = next(j for j in latest_jobs if j['asset'] == spec['asset'])
    if latest['source_version'] != spec['source_version'] or latest['state'] not in ('complete', 'reused'):
        raise ValueError('native_face_source_changed_before_publication')
    with phase('postgres.save_and_verify_face_results'), database() as db:
        from psycopg.types.json import Jsonb
        current = db.execute('''SELECT p.source_version,v.binding_digest FROM household_video_index.partitions p
            JOIN household_video_index.provenance_data v USING(asset) WHERE p.asset=%s''', (spec['asset'],)).fetchone()
        if current != (spec['source_sha256'], spec['binding_digest']):
            raise ValueError('native_face_pg_binding_changed')
        db.execute('''CREATE TABLE IF NOT EXISTS household_video_native_face_frames (
            asset text NOT NULL,source_version text NOT NULL,sample_id text NOT NULL,frame_asset uuid NOT NULL,
            receipt_sha256 text NOT NULL,evidence jsonb NOT NULL,observed double precision NOT NULL,
            PRIMARY KEY(asset,source_version,sample_id))''')
        for frame in registry['frames']:
            sample = next(s for s in selected if s['time'] == frame['timestamp'])
            evidence = {'sample': sample, 'native': frame, 'binding_digest': spec['binding_digest'],
                        'source_sha256': spec['source_sha256'], 'profile': spec['profile'],
                        'recognition': value.get('recognition')}
            db.execute('''INSERT INTO household_video_native_face_frames VALUES(%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT(asset,source_version,sample_id) DO UPDATE SET receipt_sha256=excluded.receipt_sha256,
                evidence=excluded.evidence,observed=excluded.observed''',
                (spec['asset'], spec['source_version'], sample['id'], frame['frame_asset'], pin, Jsonb(evidence), receipt['finished']))
        db.execute('''CREATE TABLE IF NOT EXISTS household_video_native_faces (
            asset text NOT NULL,source_version text NOT NULL,face_id uuid NOT NULL,frame_asset uuid NOT NULL,
            receipt_sha256 text NOT NULL,evidence jsonb NOT NULL,observed double precision NOT NULL,
            PRIMARY KEY(asset,source_version,face_id))''')
        for face in native:
            if not run:
                old = db.execute('''SELECT evidence->'body_link' FROM household_video_native_faces
                    WHERE asset=%s AND source_version=%s AND face_id=%s''',
                    (spec['asset'], spec['source_version'], face['face_id'])).fetchone()
                if old and old[0]:
                    face['body_link'] = old[0]
            db.execute('''INSERT INTO household_video_native_faces VALUES(%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT(asset,source_version,face_id) DO UPDATE SET receipt_sha256=excluded.receipt_sha256,
                evidence=excluded.evidence,observed=excluded.observed''',
                (spec['asset'], spec['source_version'], face['face_id'], face['frame_asset'], pin, Jsonb(face), receipt['finished']))
        publication = (spec['asset'],spec['source_version'],pin)
        actual = db.execute('''SELECT evidence FROM household_video_native_faces
            WHERE asset=%s AND source_version=%s AND receipt_sha256=%s ORDER BY face_id''',publication).fetchall()
        if sorted([r[0] for r in actual], key=lambda f: f['face_id']) != sorted(native, key=lambda f: f['face_id']):
            raise ValueError('native_face_pg_readback')
        frame_count = db.execute('''SELECT count(*) FROM household_video_native_face_frames
            WHERE asset=%s AND source_version=%s AND receipt_sha256=%s''',publication).fetchone()[0]
        if frame_count != len(registry['frames']):
            raise ValueError('native_face_frame_readback')
    readback = {'receipt_sha256': pin, 'table': 'public.household_video_native_faces',
                'verified_faces': len(native), 'selected_frames': len(selected), 'total_frames': len(spec['samples']),
                'native_complete': value['complete'], 'source': spec['asset'], 'observed': time.time()}
    fsync_json(root/'result.json', readback)
    print(json.dumps(readback), flush=True)


if __name__ == '__main__':
    try:
        main(Path(sys.argv[1]))
    except Exception as error:
        fsync_json(Path(sys.argv[1])/'error.json', {'error': type(error).__name__, 'detail': str(error)[:700], 'observed': time.time()})
        raise
