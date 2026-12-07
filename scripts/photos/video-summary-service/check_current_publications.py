#!/usr/bin/env python3
"""Read every current catalog asset through the candidate saved-summary API.

Run in the pinned publisher container before reader activation. Counts describe
each asset at its observation time, not an atomic snapshot across databases.
No model, composer, identity binder or publication writes are allowed.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess

from provision_k8s import KUB
from publication_operator import publisher_pod


def classify(rows: list[dict]) -> str:
    """Reject missing/ambiguous inputs and current rows without a narrative."""
    if len(rows) != 1:
        return 'input_unavailable'
    row = rows[0]
    status = row.get('summary_publication', {}).get('status')
    if status == 'current':
        return 'current' if row.get('summary') else 'invalid_current'
    return status if status in ('pending', 'input_unavailable') else 'invalid_status'


def main() -> None:
    """Execute bounded read-only coverage and stream aggregate receipts locally."""
    import inspect

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    os.environ.setdefault('KUBECONFIG', str(Path.home() / 'kubeconfig'))
    cron = json.loads(subprocess.check_output(KUB + [
        'get', 'cronjob', 'video-summary-publisher', '-n', 'video-summary', '-o', 'json']))
    pods = json.loads(subprocess.check_output(KUB + [
        'get', 'pods', '-n', 'video-summary', '-l', 'app=video-summary-publisher', '-o', 'json']))['items']
    pod, expected = publisher_pod(cron, pods)
    code = 'workers=' + repr(args.workers) + '\nimage=' + repr(expected) + '\n'
    code += inspect.getsource(classify) + '\n' + REMOTE
    subprocess.run(KUB + ['exec', '-i', '-n', 'video-summary', pod,
                         '-c', 'publisher', '--', 'python', '-'], input=code, text=True, check=True)


REMOTE = r'''
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib, json, time
from unittest.mock import patch
from video_summary_service import api, publications, reader, identity_narrative

started = datetime.now(timezone.utc).isoformat()
clock = time.monotonic()
assets = sorted(set(row['asset'] for row in api.query_catalog('all', None)))
catalog_sha256 = hashlib.sha256(json.dumps(assets).encode()).hexdigest()
counts = Counter()
errors = Counter()
def check(asset):
    rows = api.query_video(asset)
    status = classify(rows)
    reasons = None
    if status == 'input_unavailable':
        row = rows[0] if len(rows) == 1 else {}
        reasons = tuple(str(row.get(field, {}).get('status', 'missing')) for field in
            ('saved_preparation', 'immich_saved_context', 'gps_enrichment'))
    return status, reasons
unavailable = Counter()
print(json.dumps({'event': 'coverage_started', 'started_at': started,
    'assets': len(assets), 'catalog_sha256': catalog_sha256, 'image': image,
    'composer_version': publications.COMPOSER_VERSION}), flush=True)
with patch.object(reader, 'consolidate', side_effect=AssertionError('composition_forbidden')) as composer, \
     patch.object(identity_narrative, 'resolve_scope', side_effect=AssertionError('identity_binding_forbidden')) as identity, \
     patch.object(reader, 'resolve_scope', side_effect=AssertionError('identity_binding_forbidden')) as bound_identity, \
     patch.object(publications, 'publish', side_effect=AssertionError('publication_forbidden')) as writer:
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(check, asset) for asset in assets]
        for number, future in enumerate(as_completed(futures), 1):
            try:
                status, reasons = future.result()
                counts[status] += 1
                if reasons is not None: unavailable[reasons] += 1
            except Exception as error:
                counts['failed'] += 1
                errors[type(error).__name__] += 1
            if number % 100 == 0 or number == len(assets):
                print(json.dumps({'event': 'coverage_progress', 'done': number,
                    'total': len(assets), 'counts': dict(counts)}), flush=True)
ending_assets = sorted(set(row['asset'] for row in api.query_catalog('all', None)))
ending_sha = hashlib.sha256(json.dumps(ending_assets).encode()).hexdigest()
calls = {'composer': composer.call_count, 'identity_binding': identity.call_count + bound_identity.call_count, 'publisher': writer.call_count}
passed = bool(assets) and counts['current'] == len(assets) and assets == ending_assets and not any(calls.values())
print(json.dumps({'event': 'coverage_finished', 'passed': passed, 'assets': len(assets),
    'catalog_sha256': catalog_sha256, 'composer_version': publications.COMPOSER_VERSION,
    'image': image, 'started_at': started, 'finished_at': datetime.now(timezone.utc).isoformat(),
    'seconds': round(time.monotonic()-clock, 3), 'counts': dict(counts), 'errors': dict(errors),
    'ending_catalog_sha256': ending_sha, 'ending_assets': len(ending_assets),
    'added': len(set(ending_assets)-set(assets)), 'removed': len(set(assets)-set(ending_assets)),
    'unavailable_inputs': [{'preparation': key[0], 'immich': key[1], 'gps': key[2], 'count': count}
        for key, count in sorted(unavailable.items())],
    'forbidden_calls': calls, 'consistency': 'Per-asset observations during this interval; not a globally atomic snapshot.'}), flush=True)
raise SystemExit(0 if passed else 1)
'''


if __name__ == '__main__':
    main()
