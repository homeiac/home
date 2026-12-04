"""Upstream ByteTrack, YuNet and MMAction2 on pinned retained source observations."""
import argparse
from collections import Counter, defaultdict
import gc
import hashlib
import json
import os
from pathlib import Path
import socket
import time
from types import SimpleNamespace

import cv2
import numpy as np
import torch
from contracts import COCO_JOINTS, actor_windows, digest, face_link, retained_pose, resample_indices, validate_samples


def pin(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def event(stage: str, **values) -> None:
    record = {'kind': 'progress', 'stage': stage, 'observed': time.time(), **values}
    if os.environ.get('ACTION_PROGRESS_FILE'):
        target = Path(os.environ['ACTION_PROGRESS_FILE'])
        target.with_suffix('.partial').write_text(json.dumps(record))
        target.with_suffix('.partial').replace(target)
    print(json.dumps(record, allow_nan=False), flush=True)


def detections(rows: list[dict]) -> SimpleNamespace:
    """Adapt scored boxes to the unmodified upstream ByteTrack input API."""
    xyxy = np.asarray([row['box'] for row in rows], dtype=np.float32).reshape(-1, 4)
    xywh = xyxy.copy()
    xywh[:, :2] = (xyxy[:, :2] + xyxy[:, 2:]) / 2
    xywh[:, 2:] = xyxy[:, 2:] - xyxy[:, :2]
    return SimpleNamespace(xywh=xywh, conf=np.asarray([r['confidence'] for r in rows]),
                           cls=np.zeros(len(rows), dtype=np.float32))


def main(bundle: Path, artifacts: Path, output: Path, device: str) -> None:
    """Execute actual inference; raw model scores are candidates, never identities."""
    from ultralytics import YOLO
    from ultralytics.trackers.byte_tracker import BYTETracker
    from scenedetect.detectors import ContentDetector
    from scenedetect.scene_detector import FlashFilter
    import yaml

    started = time.time()
    torch.set_num_threads(2)
    torch.manual_seed(0)
    np.random.seed(0)
    if device.startswith('cuda'):
        if not torch.cuda.is_available():
            raise RuntimeError('cuda_unavailable')
        torch.cuda.set_per_process_memory_fraction(float(os.environ.get('ACTION_CUDA_MEMORY_FRACTION', '.25')))
    spec = json.loads((bundle/'input.json').read_bytes())
    samples = spec['samples']
    validate_samples(samples, spec['source_sha256'])
    manifest = json.loads((artifacts/'artifacts.json').read_bytes())
    for name, record in manifest['files'].items():
        if name.startswith('xclip/'):
            continue
        if pin(artifacts/name) != record['sha256']:
            raise ValueError('model_artifact_digest:' + name)
    extra = json.loads((artifacts/'extra-models.json').read_bytes())
    for name, record in extra['files'].items():
        if pin(artifacts/name) != record['sha256']:
            raise ValueError('extra_model_digest:' + name)
    config = yaml.safe_load((artifacts/'bytetrack.yaml').read_text())
    config['track_buffer'] = 0  # Do not reactivate an actor across an unseen gap.
    tracker = BYTETracker(SimpleNamespace(**config), frame_rate=4)
    cutter = ContentDetector(threshold=27, min_scene_len=1, filter_mode=FlashFilter.Mode.SUPPRESS)
    face_model = None  # Canonical faces run through the separate Immich/Daft stage.
    fallback = None
    by_sample = defaultdict(list)
    for row in spec['observations']:
        by_sample[row['sample_id']].append(row)
    observations, faces, cuts = [], [], []
    counters = Counter()
    scene = 0
    previous = None
    tracking_started = time.time()
    for index, sample in enumerate(samples):
        frame_path = bundle/sample['file']
        if pin(frame_path) != sample['sha256']:
            raise ValueError('frame_custody')
        image = cv2.imread(str(frame_path))
        if image is None or list(image.shape[1::-1]) != sample['geometry']['output']:
            raise ValueError('frame_geometry')
        boundary = None
        if previous and (sample['time']-previous['time'] > .75 or sample['geometry'] != previous['geometry']):
            boundary = 'time_gap_or_geometry_change'
            cutter = ContentDetector(threshold=27, min_scene_len=1, filter_mode=FlashFilter.Mode.SUPPRESS)
        if cutter.process_frame(index, image):
            boundary = 'upstream_content_cut'
        if boundary:
            scene += 1
            tracker.reset()
            cuts.append({'sample_id': sample['id'], 'time': sample['time'], 'reason': boundary})
        rows = by_sample[sample['id']]
        adapted = [retained_pose(row) for row in rows]
        use_fallback = sample.get('unprocessed_people', 0) > 0 or any(p is None for p in adapted)
        if use_fallback:
            # Frame-local replacement is explicit: preserve valid old evidence in
            # input.json; do not combine two differently localized detectors.
            if fallback is None:
                fallback = YOLO(str(artifacts/'yolo11n-pose.pt'))
            predicted = fallback.predict(image, device=device, verbose=False, conf=.25)[0]
            rows, adapted = [], []
            for j, (box, score) in enumerate(zip(predicted.boxes.xyxy.cpu().tolist(), predicted.boxes.conf.cpu().tolist())):
                rows.append({'box': box, 'confidence': score})
                adapted.append({'xy': predicted.keypoints.xy[j].cpu().tolist(),
                                'scores': predicted.keypoints.conf[j].cpu().tolist(),
                                'raw_confidence': predicted.keypoints.conf[j].cpu().tolist(),
                                'confidence_basis': 'upstream_yolo_keypoint_confidence',
                                'pose_origin': 'yolo11n_coco17_gap_fill', 'input_occurrence': None})
            counters['fallback_frames'] += 1
            counters['replaced_supported_poses_on_gap_frames'] += sum(p is not None for p in [retained_pose(r) for r in by_sample[sample['id']]])
        else:
            counters['reused_pose_frames'] += 1
            counters['reused_poses'] += len(adapted)
        current = []
        for track in tracker.update(detections(rows), image):
            detection_index = int(track[-1])
            row = rows[detection_index]
            pose = adapted[detection_index]
            if pose is None:
                raise ValueError('missing_adapted_pose')
            value = {'id': digest({'source': spec['source_sha256'], 'sample': sample['id'], 'scene': scene,
                                  'track': int(track[4]), 'profile': spec['profile']}),
                     'track': f"scene-{scene}/bytetrack-{int(track[4])}", 'scene': scene,
                     'sample_id': sample['id'], 'frame_index': index, 'time': sample['time'],
                     'pts': sample['pts'], 'time_base': sample['time_base'], 'origin_pts': sample['origin_pts'],
                     'source_sha256': spec['source_sha256'], 'frame_sha256': sample['sha256'],
                     'geometry': sample['geometry'], 'box': row['box'], 'confidence': row['confidence'],
                     'tracker_box': track[:4].tolist(), 'tracker_confidence': float(track[5]),
                     'person_id': None, 'identity_state': 'anonymous_track_candidate', **pose}
            current.append(value)
        observations.extend(current)
        detected_faces = None
        if face_model is not None:
            face_model.setInputSize((image.shape[1], image.shape[0]))
            _, detected_faces = face_model.detect(image)
        for j, face in enumerate(detected_faces if detected_faces is not None else []):
            x, y, w, h = [float(v) for v in face[:4]]
            value = {'face_id': digest({'source': spec['source_sha256'], 'sample': sample['id'],
                                       'detector': extra['files']['yunet.onnx']['sha256'], 'detection': j}),
                     'namespace': 'mmaction2-yunet-frame-v1', 'sample_id': sample['id'],
                     'source_sha256': spec['source_sha256'], 'geometry': sample['geometry'],
                     'pts': sample['pts'], 'time_base': sample['time_base'], 'origin_pts': sample['origin_pts'],
                     'time': sample['time'], 'box': [x, y, x+w, y+h], 'score': float(face[-1]),
                     'landmarks_xy': face[4:14].reshape(5, 2).tolist(),
                     'identity_status': 'unidentified_detection', 'person_id': None}
            value['body_link'] = face_link(value, current)
            faces.append(value)
        counters['frames'] += 1
        previous = sample
        if index % 20 == 0:
            event('pose_track_face', frame=index+1, frames=len(samples), tracks=len({o['track'] for o in observations}))
    tracking_seconds = time.time()-tracking_started
    del fallback
    gc.collect()
    if device.startswith('cuda'):
        torch.cuda.empty_cache()
    windows = actor_windows(observations)
    lookup = {o['id']: o for o in observations}
    from mmaction.apis import init_recognizer, inference_recognizer
    from mmengine.config import Config
    heads = {'ntu60': 'slowonly_r50_8xb16-u48-240e_ntu60-xsub-keypoint',
             'ucf101': 'slowonly_kinetics400-pretrained-r50_8xb16-u48-120e_ucf101-split1-keypoint'}
    inventories = {}
    for head, stem in heads.items():
        config_path = artifacts/'configs/skeleton/posec3d'/(stem+'.py')
        cfg = Config.fromfile(str(config_path))
        cfg.model['test_cfg'] = {'max_testing_views': 1}
        model = init_recognizer(cfg, str(artifacts/(head+'.pth')), device=device)
        labels_path = artifacts/('tools/data/skeleton/label_map_ntu60.txt' if head == 'ntu60' else 'tools/data/ucf101/label_map.txt')
        labels = labels_path.read_text().splitlines()
        inventories[head] = {'labels': labels, 'labels_sha256': pin(labels_path), 'config_sha256': pin(config_path),
                             'weights_sha256': pin(artifacts/(head+'.pth')), 'num_classes': len(labels),
                             'score_semantics': 'upstream average_clips probability; uncalibrated action candidate'}
        for index, window in enumerate(windows):
            if window['status'] != 'ready':
                continue
            rows = [lookup[key] for key in window['observations']]
            mapping = resample_indices([r['time'] for r in rows])
            indices = mapping['indices']
            xy = np.asarray([[rows[i]['xy'] for i in indices]], dtype=np.float32)
            scores = np.asarray([[rows[i]['scores'] for i in indices]], dtype=np.float32)
            # Upstream heatmaps weight visibility; low-support joints are zeroed,
            # while original coordinates/confidences remain in the evidence.
            xy[scores < .5] = 0
            scores[scores < .5] = 0
            if not np.isfinite(xy).all() or xy.shape != (1, 48, 17, 2):
                raise ValueError('coco_model_input')
            width, height = rows[0]['geometry']['output']
            data = {'frame_dir': window['id'], 'label': -1, 'img_shape': (height, width),
                    'original_shape': (height, width), 'start_index': 0, 'modality': 'Pose',
                    'total_frames': 48, 'keypoint': xy, 'keypoint_score': scores}
            before = time.time()
            if device.startswith('cuda'):
                torch.cuda.reset_peak_memory_stats()
            with torch.inference_mode():
                prediction = inference_recognizer(model, data)
            if device.startswith('cuda'):
                torch.cuda.synchronize()
            raw_scores = prediction.pred_score.detach().cpu().tolist()
            if len(raw_scores) != len(labels) or any(not np.isfinite(v) for v in raw_scores):
                raise ValueError('class_inventory_mismatch')
            window.setdefault('models', {})[head] = {'scores': raw_scores, 'seconds': time.time()-before,
                'device': str(prediction.pred_score.device), 'model_device': str(next(model.parameters()).device),
                'peak_allocated_bytes': torch.cuda.max_memory_allocated() if device.startswith('cuda') else None,
                'peak_reserved_bytes': torch.cuda.max_memory_reserved() if device.startswith('cuda') else None,
                'sample_mapping': mapping, 'upstream_test_views': 20, 'max_testing_views': 1}
            event('action', head=head, window=index+1, windows=len(windows))
        del model
        gc.collect()
        if device.startswith('cuda'):
            torch.cuda.empty_cache()
    result = {'version': 1, 'asset': spec['asset'], 'source_version': spec['source_version'],
              'source_sha256': spec['source_sha256'], 'profile': spec['profile'], 'input_sha256': pin(bundle/'input.json'),
              'source_manifest_sha256': spec['manifest_sha256'], 'source_binding_digest': spec['binding_digest'],
              'started': started, 'finished': time.time(), 'worker': socket.gethostname(), 'backend': device,
              'torch': torch.__version__, 'coco_joints': COCO_JOINTS, 'observations': observations,
              'faces': faces, 'windows': windows, 'class_inventories': inventories, 'cuts': cuts,
              'reuse': dict(counters), 'timings': {'pose_track_face_seconds': tracking_seconds},
              'coverage': spec['coverage'], 'native_claim_mutations': 0,
              'semantics': 'anonymous sampled-track window classification candidates; not action boundaries or named people',
              'role_status': 'not_inferred_by_action_classifier', 'semantic_acceptance': 'unreviewed'}
    output.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(result, sort_keys=True, allow_nan=False)
    with output.with_suffix('.partial').open('w') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
    output.with_suffix('.partial').replace(output)
    event('result_written', output_sha256=pin(output), observations=len(observations), faces=len(faces), windows=len(windows))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for name in ('bundle', 'artifacts', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    p.add_argument('--device', default='cuda:0')
    args = p.parse_args()
    main(args.bundle, args.artifacts, args.output, args.device)
