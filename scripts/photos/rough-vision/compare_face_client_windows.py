"""Compare source-unique saved frame rates from two private status snapshots."""
import argparse
import json
from pathlib import Path


def snapshot(path: Path) -> dict:
    """Recover observer time, counters, and effective slots from status output."""
    document = json.loads(path.read_text())
    if 'ActiveState=active' not in document['service']:
        raise ValueError('face_service_not_active_in_snapshot')
    metrics = {}
    for line in document['metrics'].splitlines():
        name, value = line.split('}',1)
        metrics[name.split('{',1)[0].removeprefix('video_face_backfill_')] = float(value)
    required = ('observed_timestamp_seconds','client_slots','saved_frames','scope_frames',
                'remaining_frames','held_frames')
    return {key:metrics[key] for key in required}


def main() -> None:
    """Use exact observation timestamps rather than command or wall-clock time."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path)
    args = parser.parse_args()
    before, after = snapshot(args.before), snapshot(args.after)
    elapsed = after['observed_timestamp_seconds'] - before['observed_timestamp_seconds']
    added = after['saved_frames'] - before['saved_frames']
    if elapsed <= 0 or added < 0 or before['client_slots'] != after['client_slots']:
        raise ValueError('incomparable_face_status_window')
    if before['scope_frames'] != after['scope_frames']:
        raise ValueError('face_scope_changed')
    rate = added*60/elapsed
    print(json.dumps({'slots':int(after['client_slots']),'window_seconds':elapsed,
                      'saved_frames':int(added),'saved_per_minute':rate,
                      'held_frames':int(after['held_frames']),
                      'run_days_if_sustained':after['remaining_frames']/(rate*1440) if rate else None},indent=2))


if __name__ == '__main__':
    main()
