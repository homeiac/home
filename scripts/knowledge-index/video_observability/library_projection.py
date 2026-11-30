"""Project video queue drain from measured original bytes, duration, and per-job cost."""
import hashlib
import json
import math
import sqlite3
from pathlib import Path


def positive(value):
    """Require a positive finite measurement."""
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError("invalid projection input")
    return value


def inventory(db):
    """Count a transition from queued to running exactly once."""
    result = {}
    rows = db.execute("""
        SELECT CASE
            WHEN duration_ms IS NULL OR bytes IS NULL OR duration_ms<=0 OR bytes<=0 THEN 'unknown'
            WHEN duration_ms<=31000 AND bytes<=67108864 THEN 'short'
            WHEN duration_ms>31000 AND bytes>67108864 THEN 'long_large'
            WHEN duration_ms>31000 THEN 'long'
            ELSE 'large' END AS stratum,
            count(*), sum(bytes), sum(duration_ms)
        FROM jobs WHERE state IN ('pending','running','blocked_source')
        GROUP BY stratum
    """)
    for stratum, count, size, duration_ms in rows:
        result[stratum] = (count, size or 0, (duration_ms or 0) / 1000)
    return result


def project(calibration, remaining):
    """Return conditional elapsed seconds; missing scope/measurements withhold the estimate."""
    if calibration['version'] != 1 or 'unknown' in remaining:
        return None
    if not remaining:
        return 0.0
    # These are non-overlapping components of the actual closed baseline window.
    totals = dict.fromkeys(('bytes', 'source_seconds', 'jobs', 'stage', 'compute', 'other'), 0.0)
    for cycle in calibration['cycles']:
        for key in totals:
            totals[key] += positive(cycle[key])
    active_wall = totals['stage'] + totals['compute'] + totals['other']
    elapsed = positive(calibration['elapsed'])
    if not 0 < active_wall <= elapsed + 0.001:
        raise ValueError("inconsistent baseline wall time")
    active = sum(size * totals['stage'] / totals['bytes']
                 + seconds * totals['compute'] / totals['source_seconds']
                 + count * totals['other'] / totals['jobs']
                 for count, size, seconds in remaining.values())
    return active * elapsed / active_wall


def remaining_seconds(db, pinned):
    """Read a pinned aggregate calibration and recompute using the live queue snapshot."""
    raw = Path(pinned['path']).read_bytes()
    if hashlib.sha256(raw).hexdigest() != pinned['sha256']:
        raise ValueError("calibration digest mismatch")
    return project(json.loads(raw), inventory(db))


def calibrate(roots):
    """Convert previously adopted, non-overlapping batch receipts into public aggregate units."""
    seen = set()
    cycles = []
    for root in roots:
        for batch in json.loads((root / 'progress.json').read_bytes())['batches']:
            if batch['state'] != 'adopted':
                continue
            folder = root / batch['attempt']
            receipt = json.loads((folder / 'receipt.json').read_bytes())
            items = json.loads((folder / 'queue.json').read_bytes())['items']
            ids = {item['asset'] for item in items}
            if (not receipt['all_reaped'] or len(ids) != len(items) or seen.intersection(ids)
                    or len(items) != batch['sources'] or len(receipt['completed']) != batch['completed']
                    or len(receipt['completed']) + len(receipt['failed']) != len(items)):
                raise ValueError("unsettled or duplicated training work")
            seen.update(ids)
            start, end = batch['started'], batch['released']
            stage = receipt['started'] - start
            compute = receipt['elapsed']
            native = [item['native'] for item in items]
            cycles.append(dict(start=start, end=end, jobs=len(items), saved=batch['completed'],
                               bytes=sum(positive(n['bytes']) for n in native),
                               source_seconds=sum(positive(n['duration']) for n in native) / 1000,
                               stage=positive(stage), compute=positive(compute),
                               other=positive(end - start - stage - compute)))
    cycles.sort(key=lambda c: c['start'])
    if not cycles or any(a['end'] > b['start'] for a, b in zip(cycles, cycles[1:])):
        raise ValueError("missing or overlapping calibration intervals")
    return dict(version=1, elapsed=cycles[-1]['end'] - cycles[0]['start'], cycles=cycles)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('queue', type=Path)
    parser.add_argument('roots', type=Path, nargs='+')
    parser.add_argument('--calibration-out', type=Path)
    args = parser.parse_args()
    calibration = calibrate(args.roots)
    db = sqlite3.connect(args.queue.resolve().as_uri() + '?mode=ro', uri=True)
    try:
        remaining = inventory(db)
    finally:
        db.close()
    if args.calibration_out:
        args.calibration_out.write_text(json.dumps(calibration, sort_keys=True) + '\n')
    print(json.dumps(dict(pending=remaining, projected_seconds=project(calibration, remaining),
                          calibration=calibration)))
