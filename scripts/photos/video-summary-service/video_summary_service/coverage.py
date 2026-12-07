"""Read-only full-catalog verification, run in an isolated Kubernetes Job."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
import time
from unittest.mock import patch

from . import api, identity_narrative, publications, reader


class ForbiddenCall:
    """Count rejected calls without retaining their potentially large arguments."""

    def __init__(self, label: str) -> None:
        self.label = label
        self.call_count = 0

    def __call__(self, *args: object, **kwargs: object) -> None:
        self.call_count += 1
        raise AssertionError(self.label)


def classify(rows: list[dict]) -> str:
    """Reject missing/ambiguous inputs and current rows without a narrative."""
    if len(rows) != 1:
        return 'input_unavailable'
    row = rows[0]
    status = row.get('summary_publication', {}).get('status')
    if status == 'current':
        return 'current' if row.get('summary') else 'invalid_current'
    return status if status in ('pending', 'input_unavailable') else 'invalid_status'


def run() -> int:
    """Observe one packet at a time and emit a complete or explicitly failed receipt."""
    started = datetime.now(timezone.utc).isoformat()
    clock = time.monotonic()
    assets = sorted(set(row['asset'] for row in api.query_catalog('all', None)))
    catalog_sha256 = hashlib.sha256(json.dumps(assets).encode()).hexdigest()
    counts, errors, unavailable = Counter(), Counter(), Counter()
    base = {'started_at': started, 'assets': len(assets), 'catalog_sha256': catalog_sha256,
            'composer_version': publications.COMPOSER_VERSION,
            'image': os.environ.get('VIDEO_SUMMARY_IMAGE', 'unknown'), 'workers': 1}
    print(json.dumps({'event': 'coverage_started', **base}), flush=True)
    with patch.object(reader, 'consolidate', new=ForbiddenCall('composition_forbidden')) as composer, \
         patch.object(identity_narrative, 'resolve_scope', new=ForbiddenCall('identity_binding_forbidden')) as identity, \
         patch.object(reader, 'resolve_scope', new=ForbiddenCall('identity_binding_forbidden')) as bound_identity, \
         patch.object(publications, 'publish', new=ForbiddenCall('publication_forbidden')) as writer:
        for number, asset in enumerate(assets, 1):
            try:
                rows = api.query_video(asset)
                status = classify(rows)
                counts[status] += 1
                if status == 'input_unavailable':
                    row = rows[0] if len(rows) == 1 else {}
                    reasons = tuple(str(row.get(field, {}).get('status', 'missing')) for field in
                        ('saved_preparation', 'immich_saved_context', 'gps_enrichment'))
                    unavailable[reasons] += 1
                    del row
                del rows
            except Exception as error:
                counts['failed'] += 1
                errors[type(error).__name__] += 1
            finally:
                rows = None
                row = None
            if number % 25 == 0 or number == len(assets):
                print(json.dumps({'event': 'coverage_progress', 'done': number,
                    'total': len(assets), 'counts': dict(counts)}), flush=True)
    ending_assets = sorted(set(row['asset'] for row in api.query_catalog('all', None)))
    ending_sha = hashlib.sha256(json.dumps(ending_assets).encode()).hexdigest()
    calls = {'composer': composer.call_count,
             'identity_binding': identity.call_count + bound_identity.call_count,
             'publisher': writer.call_count}
    passed = bool(assets) and counts['current'] == len(assets) and assets == ending_assets and not any(calls.values())
    print(json.dumps({'event': 'coverage_finished', **base, 'passed': passed,
        'finished_at': datetime.now(timezone.utc).isoformat(),
        'seconds': round(time.monotonic()-clock, 3), 'counts': dict(counts), 'errors': dict(errors),
        'ending_catalog_sha256': ending_sha, 'ending_assets': len(ending_assets),
        'added': len(set(ending_assets)-set(assets)), 'removed': len(set(assets)-set(ending_assets)),
        'unavailable_inputs': [{'preparation': key[0], 'immich': key[1], 'gps': key[2], 'count': count}
            for key, count in sorted(unavailable.items())],
        'forbidden_calls': calls,
        'consistency': 'Per-asset observations during this interval; not a globally atomic snapshot.'}), flush=True)
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(run())
