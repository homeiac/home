"""Daft A/B/B/A trial of read-only Immich client capacity on saved retained frames."""
import asyncio
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

import daft

SOURCE, ROOT = sys.argv[1:3]
sys.path.insert(0, SOURCE)
from cricket import immich_frames
from cricket.mac_face_transport import request_mac

DESTINATIONS = {
    'piglet': ('deploy/immich-sync', None),
    'still-fawn': ('deploy/immich-face-bridge-still-fawn', 'k3s-vm-still-fawn'),
    'pve': ('deploy/immich-face-bridge-pve', 'k3s-vm-pve'),
    'fun-bedbug': ('pod/face-capacity-client-canary', 'k3s-vm-fun-bedbug'),
}


def kubectl(route: str) -> list[str]:
    """Run the deployed readback adapter on the exact selected node."""
    return ['/var/lib/household-video/kubectl', '--kubeconfig', '/var/lib/household-video/kubeconfig',
            '-n', 'immich-pilot', 'exec', '-i', DESTINATIONS[route][0], '--']


def read_batch(route: str, packets: list[dict]) -> dict:
    """Attest the destination and hash native results without exporting any IDs."""
    if route == 'mac':
        values = request_mac(packets)
    else:
        values = immich_frames.request_batch(packets, route)
        _, node = DESTINATIONS[route]
        if node and any(value['node'] != node for value in values):
            raise ValueError('Client trial reached an unexpected node')
    if len(values) != len(packets):
        raise ValueError('Incomplete client trial')
    payload = [(value['frame_asset'], value['visibility'],
                sorted(json.dumps(face, sort_keys=True) for face in value['faces'])) for value in values]
    return {'route': route, 'sha256': hashlib.sha256(json.dumps(payload).encode()).hexdigest()}


def eligible_batches(root: Path, size: int) -> list[list[dict]]:
    """Use settled native receipts and existing frame IDs, which select the GET path."""
    batches = []
    seen = set()
    cutoff = time.time() - 900
    paths = root.glob('face-backfill/runs/*/*/*/*/faces/*.json')
    for path in sorted(paths, key=lambda item: item.stat().st_mtime, reverse=True):
        try:
            receipt = json.loads((path.parent.parent / 'result.json').read_bytes())
            if not receipt['native_complete'] or receipt['observed'] > cutoff:
                continue
            registry = json.loads(path.read_bytes())
        except FileNotFoundError:
            continue
        if registry['asset'] != receipt['source'] or registry['asset'] in seen:
            continue
        rows = [row for row in registry['frames'] if row['state'] == 'detected' and row.get('frame_asset')]
        if len(rows) < 4:
            continue
        seen.add(registry['asset'])
        batches.append([{'asset': registry['asset'], 'owner': registry['owner'],
                         'frame_asset': row['frame_asset']} for row in rows[:4]])
        if len(batches) == size:
            return batches
    raise ValueError('Insufficient completed-source frame batches')


def trial(batches: list[list[dict]], routes: tuple[str, ...]) -> tuple[dict, list[str]]:
    """Use Daft to run one bounded async read worker per participating client."""
    @daft.func(return_dtype=daft.DataType.string(), use_process=False,
               max_concurrency=len(routes), max_retries=0)
    async def lane(encoded: str) -> str:
        route, ids = json.loads(encoded)
        rows = []
        for index in ids:
            result = await asyncio.to_thread(read_batch, route, batches[index])
            rows.append((index, result))
        return json.dumps(rows)

    work = [{'lane': json.dumps([route, list(range(index, len(batches), len(routes)))])}
            for index, route in enumerate(routes)]
    started = time.monotonic()
    frame = daft.from_pylist(work).select(lane(daft.col('lane')).alias('receipt'))
    replies = frame.to_arrow().to_pylist()
    seconds = time.monotonic() - started
    results = sorted(row for reply in replies for row in json.loads(reply['receipt']))
    if {row['route'] for _, row in results} != set(routes):
        raise ValueError('A selected client did not participate')
    return ({'seconds': seconds, 'frames_per_minute': len(batches) * 4 * 60 / seconds},
            [row['sha256'] for _, row in results])


def main() -> None:
    """Measure fleet and fleet-plus-candidate using identical batches in each arm."""
    immich_frames.kubectl = kubectl
    fleet = ('piglet', 'still-fawn', 'pve')
    if '--without-mac' not in sys.argv:
        fleet += ('mac',)
    batches = eligible_batches(Path(ROOT), 2 * (len(fleet) + 1))
    expanded = (*fleet, 'fun-bedbug')
    for route in expanded:
        read_batch(route, batches[0])
    rates = {'baseline': [], 'expanded': []}
    expected = None
    for name, routes in [('baseline', fleet), ('expanded', expanded),
                         ('expanded', expanded), ('baseline', fleet)]:
        timing, signatures = trial(batches, routes)
        if expected is not None and signatures != expected:
            raise ValueError('Native readback differed between matched trials')
        expected = signatures
        rates[name].append(timing)
    print(json.dumps({'engine': 'Daft', 'frames_per_trial': len(batches) * 4,
                      'baseline_routes': fleet, 'same_native_results': True,
                      'trials': rates, 'median_frames_per_minute':
                      {arm: statistics.median(row['frames_per_minute'] for row in rows)
                       for arm, rows in rates.items()}}))


if __name__ == '__main__':
    main()
