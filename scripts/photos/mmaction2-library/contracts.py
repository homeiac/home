"""Source, time, pose and actor-window contracts for upstream model adapters."""
from collections import defaultdict
from fractions import Fraction
import hashlib
import json
import math

COCO_FROM_MEDIAPIPE = (0, 2, 5, 7, 8, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)
COCO_JOINTS = ('nose', 'left_eye', 'right_eye', 'left_ear', 'right_ear',
               'left_shoulder', 'right_shoulder', 'left_elbow', 'right_elbow',
               'left_wrist', 'right_wrist', 'left_hip', 'right_hip', 'left_knee',
               'right_knee', 'left_ankle', 'right_ankle')


def digest(value: dict) -> str:
    """Hash an exact JSON contract, rejecting nonfinite model outputs."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def sample_time(sample: dict) -> Fraction:
    """Use original PTS, never reconstruct time from nominal FPS or sample index."""
    if type(sample['pts']) is not int or type(sample['origin_pts']) is not int:
        raise ValueError('integer_pts_required')
    base = Fraction(sample['time_base'])
    when = (sample['pts'] - sample['origin_pts']) * base
    if base <= 0 or when < 0 or not math.isclose(float(when), sample['time'], abs_tol=1e-6):
        raise ValueError('source_clock_mismatch')
    return when


def validate_samples(samples: list[dict], source_sha256: str) -> None:
    """Refuse duplicate IDs, changed sources, nonmonotonic clocks or unknown geometry."""
    if not samples or len({s['id'] for s in samples}) != len(samples):
        raise ValueError('empty_or_duplicate_samples')
    previous = None
    for sample in samples:
        when = sample_time(sample)
        if previous is not None and when <= previous:
            raise ValueError('nonmonotonic_source_time')
        if sample['source_sha256'] != source_sha256:
            raise ValueError('frame_source_mismatch')
        if len(sample['sha256']) != 64 or len(sample['geometry']['output']) != 2:
            raise ValueError('frame_identity_or_geometry')
        previous = when


def retained_pose(observation: dict) -> dict | None:
    """Project only supported original MediaPipe coordinates; retain raw confidence."""
    points = observation.get('landmarks')
    if points is None or observation.get('pose_state') != 'supported_roi_pose':
        return None
    if len(points) != 39 or any(len(p) != 5 for p in points):
        raise ValueError('mediapipe39_contract')
    if any(not math.isfinite(v) for p in points for v in p):
        raise ValueError('nonfinite_pose')
    selected = [points[i] for i in COCO_FROM_MEDIAPIPE]
    confidence = [min(p[3], p[4]) for p in selected]
    if any(not 0 <= v <= 1 for v in confidence):
        raise ValueError('pose_confidence_range')
    return {'xy': [p[:2] for p in selected], 'scores': confidence,
            'raw_confidence': [[p[3], p[4]] for p in selected],
            'confidence_basis': 'min_mediapipe_visibility_presence',
            'input_occurrence': observation['id'], 'pose_origin': 'retained_mediapipe39_to_coco17'}


def actor_windows(observations: list[dict], seconds: float = 6, stride: float = 3) -> list[dict]:
    """Bound windows to consecutive observed actor segments, with no gap filling."""
    groups = defaultdict(list)
    for observation in observations:
        groups[observation['track']].append(observation)
    windows = []
    for track, rows in sorted(groups.items()):
        rows.sort(key=lambda r: r['frame_index'])
        segments = []
        for row in rows:
            if (not segments or row['frame_index'] != segments[-1][-1]['frame_index'] + 1
                    or row['time'] - segments[-1][-1]['time'] > .75):
                segments.append([])
            segments[-1].append(row)
        for segment_index, segment in enumerate(segments):
            left = 0
            while left < len(segment):
                chosen = [r for r in segment[left:] if r['time'] <= segment[left]['time'] + seconds]
                window = {'track': track, 'segment': segment_index, 'start': chosen[0]['time'],
                          'end': chosen[-1]['time'], 'observations': [r['id'] for r in chosen],
                          'sample_ids': [r['sample_id'] for r in chosen],
                          'status': 'ready' if len(chosen) >= 8 and chosen[-1]['time']-chosen[0]['time'] >= 1 else 'insufficient_support'}
                window['pose_support'] = pose_support(chosen)
                if window['status'] == 'ready' and not window['pose_support']['sufficient']:
                    window['status'] = 'insufficient_pose_support'
                window['id'] = digest(window)
                windows.append(window)
                if chosen[-1] is segment[-1]:
                    break
                target = segment[left]['time'] + stride
                left = next(i for i in range(left + 1, len(segment)) if segment[i]['time'] >= target)
    return windows


def pose_support(rows: list[dict]) -> dict:
    """Require observed body support before creating heatmaps, not just timestamps.

    This conservative admission policy is not an accuracy calibration: at least
    six confident joints, including two torso joints, in eight observations over
    one second, comprising at least half the window. Raw scores remain intact.
    """
    supported = []
    for index, row in enumerate(rows):
        scores = row.get('scores', [])
        if len(scores) != 17 or any(not math.isfinite(s) or not 0 <= s <= 1 for s in scores):
            raise ValueError('coco17_confidence_contract')
        if sum(s >= .5 for s in scores) >= 6 and sum(scores[j] >= .5 for j in (5, 6, 11, 12)) >= 2:
            supported.append(index)
    span = rows[supported[-1]]['time']-rows[supported[0]]['time'] if supported else 0
    return {'policy': 'coco17-six-joints-two-torso-eight-observations-v1',
            'supported_indices': supported, 'supported_observations': len(supported),
            'total_observations': len(rows), 'supported_span_seconds': span,
            'sufficient': len(supported) >= 8 and len(supported)*2 >= len(rows) and span >= 1}


def resample_indices(times: list[float], count: int = 48) -> dict:
    """Record nearest observed support and timing error for uniform model sampling."""
    if len(times) < 2 or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError('nonmonotonic_actor_times')
    target = [times[0] + i*(times[-1]-times[0])/(count-1) for i in range(count)]
    indices = [min(range(len(times)), key=lambda j: abs(times[j]-t)) for t in target]
    return {'indices': indices, 'target_seconds': target,
            'observed_seconds': [times[i] for i in indices],
            'duplicate_selections': count-len(set(indices)),
            'max_residual_seconds': max(abs(times[i]-t) for i, t in zip(indices, target)),
            'method': 'nearest_actual_observation_no_interpolation'}


def face_link(face: dict, observations: list[dict]) -> dict:
    """Conservative same-frame containment candidate; never infer stable identity."""
    # Exact source/sample/geometry are supplied by the persisted face producer.
    candidates = []
    for row in observations:
        if (row['sample_id'] != face['sample_id'] or row['source_sha256'] != face['source_sha256']
                or row['geometry'] != face['geometry']):
            continue
        l, t, r, b = row['box']; fl, ft, fr, fb = face['box']
        if l <= fl < fr <= r and t <= ft < fb <= b:
            candidates.append(row['id'])
    return {'face_id': face['face_id'], 'candidate_observations': candidates,
            'status': 'candidate_unique_containment' if len(candidates) == 1 else
                      'ambiguous' if candidates else 'unlinked',
            'person_id': None, 'identity_status': 'not_established',
            'method': 'same_frame_source_geometry_full_face_containment'}
