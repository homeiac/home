"""Enrich retained images with Daft, leaving canonical video evidence read-only.

New hand detections are per-frame candidates, not person identities or temporal
tracks. Existing body pose results are reused, never recomputed here.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import importlib.metadata
import json
import logging
import os
from pathlib import Path
import socket
import time

import daft
from daft.functions import decode_image


def digest(raw: bytes) -> str:
    """Return exact retained-byte identity."""
    return hashlib.sha256(raw).hexdigest()


def make_rows(audit: dict, max_frames: int) -> tuple[list[dict], dict]:
    """Select a fixed bounded cohort and validate all referenced bytes."""
    rows: list[dict] = []
    counts: collections.Counter = collections.Counter()
    for example in audit['examples']:
        path = Path(example['reference'])
        raw = path.read_bytes()
        if digest(raw) != example['digest']:
            raise ValueError('manifest_changed')
        payload = json.loads(raw)['payload']
        by_sample: dict[str, list] = collections.defaultdict(list)
        for obs in payload['observations']:
            by_sample[obs['sample_id']].append(obs)
        samples = payload['samples']
        # Spread across a source; ordering and timestamps remain explicit.
        budget = max(1, max_frames // len(audit['examples']))
        step = max(1, len(samples) // budget)
        for sample in samples[::step][:budget]:
            if len(rows) >= max_frames:
                break
            frame = (path.parent / sample['file']).resolve()
            counts['selected'] += 1
            if not frame.is_file():
                counts['missing'] += 1
                continue
            image = frame.read_bytes()
            if digest(image) != sample['sha256']:
                raise ValueError('retained_frame_digest_mismatch')
            observations = by_sample[sample['id']]
            rows.append({
                'asset': example['asset'], 'sample_id': sample['id'],
                'source_sha256': payload['source_sha256'],
                'manifest_sha256': example['digest'],
                'profile_json': json.dumps(payload['profile'], sort_keys=True),
                'frame_path': str(frame), 'frame_sha256': sample['sha256'],
                'time_seconds': float(sample['time']), 'pts': int(sample['pts']),
                'time_base': sample['time_base'], 'image_bytes': image,
                'geometry_json': json.dumps(sample['geometry'], sort_keys=True),
                'body_observations_json': json.dumps(observations, sort_keys=True),
                'existing_body_count': len(observations),
                'existing_pose_count': sum(bool(o.get('landmarks')) for o in observations),
            })
    if not rows:
        raise ValueError('no_verified_frames')
    return rows, dict(counts)


@daft.func(return_dtype=daft.DataType.string(), cpus=1)
def image_metrics(image) -> str:
    """Compute repeatable image measurements, recording actual executor identity."""
    import numpy as np
    from PIL import Image

    arr = np.asarray(image, dtype=np.float32)
    gray = arr[:, :, :3].mean(axis=2)
    tiny = np.asarray(Image.fromarray(arr.astype('uint8')).convert('L').resize((9, 8)))
    bits = (tiny[:, 1:] > tiny[:, :-1]).flatten()
    value = sum(int(bit) << i for i, bit in enumerate(bits))
    result = {
        'width': int(arr.shape[1]), 'height': int(arr.shape[0]),
        'mean_luma': float(gray.mean()), 'luma_stddev': float(gray.std()),
        'gradient_energy': float(np.square(np.diff(gray, axis=0)).mean()
                                 + np.square(np.diff(gray, axis=1)).mean()),
        'dhash64': f'{value:016x}', 'hostname': socket.gethostname(), 'pid': os.getpid(),
    }
    try:
        import ray
        if ray.is_initialized():
            result['ray_node_id'] = ray.get_runtime_context().get_node_id()
    except ImportError:
        pass
    return json.dumps(result, sort_keys=True)


def main() -> None:
    """Run a finite derived-data experiment under server systemd ownership."""
    parser = argparse.ArgumentParser()
    parser.add_argument('--audit', type=Path, default=Path('/var/lib/household-video-daft/audit.json'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--max-frames', type=int, default=24)
    parser.add_argument('--runner', choices=['native', 'ray'], default='native')
    parser.add_argument('--ray-address')
    parser.add_argument('--hands', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.max_frames <= 256:
        raise ValueError('bounded_prototype_frame_count')
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    start = time.time()
    rows, selection = make_rows(json.loads(args.audit.read_bytes()), args.max_frames)
    # Freeze the input cohort before executing any optional model work.
    bindings = [{k: v for k, v in row.items() if k != 'image_bytes'} for row in rows]
    (args.output/'inputs.json').write_text(json.dumps(bindings, sort_keys=True))
    ray_nodes = []
    if args.runner == 'ray':
        import ray
        if args.ray_address:
            ray.init(address=args.ray_address)
        else:
            ray.init(num_cpus=2, include_dashboard=False, object_store_memory=100*1024*1024,
                     _memory=768*1024*1024, _node_ip_address='127.0.0.1')
        daft.set_runner_ray()
        ray_nodes = [{'node_id': n['NodeID'], 'alive': n['Alive'], 'address': n['NodeManagerAddress']}
                     for n in ray.nodes()]
    frame = daft.from_pylist(rows)
    if args.runner == 'ray':
        frame = frame.into_partitions(min(8, len(rows)))
    frame = frame.with_column('image', decode_image(daft.col('image_bytes')))
    frame = frame.with_column('image_metrics', image_metrics(daft.col('image')))
    if args.hands:
        from daft_physical_ai.hands import track_hands
        frame = frame.with_column('hands', track_hands(daft.col('image'), method='mediapipe', num_hands=8))
    # Arrow results return to the server driver; workers need no shared path.
    table = frame.exclude('image', 'image_bytes').to_arrow()
    import pyarrow.parquet as pq
    pq.write_table(table, args.output/'enriched.parquet')
    readback = pq.read_table(args.output/'enriched.parquet').to_pylist()
    if len(readback) != len(rows):
        raise ValueError('parquet_row_loss')
    metrics = [json.loads(r['image_metrics']) for r in readback]
    hands = [h for r in readback for h in r.get('hands', [])]
    for hand in hands:
        if len(hand['kp2d']) != 21 or any(len(point) != 2 for point in hand['kp2d']):
            raise ValueError('invalid_hand_schema')
    summary = {
        'daft': daft.__version__, 'runner': args.runner, 'driver_host': socket.gethostname(),
        'driver_pid': os.getpid(), 'start': start, 'elapsed_seconds': time.time()-start,
        'selection': selection, 'frames_read': len(rows), 'sources': len(set(r['asset'] for r in rows)),
        'input_image_bytes': sum(len(r['image_bytes']) for r in rows),
        'reused_body_observations': sum(r['existing_body_count'] for r in rows),
        'reused_body_poses': sum(r['existing_pose_count'] for r in rows),
        'new_hand_detections': len(hands), 'frames_with_hands': sum(bool(r.get('hands')) for r in readback),
        'hands_enabled': args.hands, 'new_body_model_calls': 0,
        'canonical_writes': 0, 'cross_frame_tracking_verified': False,
        'executor_hosts': sorted(set(m['hostname'] for m in metrics)),
        'executor_pids': sorted(set(m['pid'] for m in metrics)),
        'ray_nodes': ray_nodes,
        'executor_ray_nodes': sorted(set(m.get('ray_node_id', '') for m in metrics)),
        'output_sha256': digest((args.output/'enriched.parquet').read_bytes()),
        'input_sha256': digest((args.output/'inputs.json').read_bytes()),
        'versions': {p: importlib.metadata.version(p) for p in
                     (['daft', 'pyarrow'] + (['daft-physical-ai', 'mediapipe'] if args.hands else [])
                      + (['ray'] if args.runner == 'ray' else []))},
    }
    if args.hands:
        model=Path(os.environ.get('DAFT_PHYSICAL_AI_CACHE', str(Path.home()/'.cache/daft_physical_ai')))/'hand_landmarker.task'
        import daft_physical_ai.hands._mediapipe as implementation
        summary['hand_profile']={'method':'mediapipe','num_hands':8,'min_confidence':0.3,
            'model_sha256':digest(model.read_bytes()),
            'implementation_sha256':digest(Path(implementation.__file__).read_bytes()),
            'interpretation':'per-frame hand landmarks; no persistent cross-frame identity'}
    (args.output/'summary.json').write_text(json.dumps(summary, indent=2))
    logging.warning('%s', json.dumps(summary))
    if args.runner == 'ray':
        ray.shutdown()


if __name__ == '__main__':
    main()
