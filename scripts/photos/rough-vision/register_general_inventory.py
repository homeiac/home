"""Register the native video inventory in the existing Piglet rough queue."""
import argparse
import json
from pathlib import Path

from enrichment_client import remote
from enrichment_repository import encoded
from rollout_io import seal

PROFILE = 'general-daft-library-v1'
REGISTER = r"""
import json, pathlib, sys, time

request = json.load(sys.stdin)
sys.path.insert(0, str(pathlib.Path(request['server_script']).parent))
import rollout_store as store

database, snapshot = store.native()
jobs, stages = snapshot()
if len(jobs) != request['expected_count'] or len({job['asset'] for job in jobs}) != len(jobs):
    raise ValueError('native_inventory_membership_changed')
schema = store.SCHEMA
profile = request['profile']
with database() as db:
    db.execute("SET LOCAL lock_timeout = '5s'")
    db.execute("SET LOCAL statement_timeout = '15s'")
    existing = db.execute(f'SELECT asset FROM {schema}.rough_campaign_sources WHERE profile=%s',
                          (profile,)).fetchall()
    if {row[0] for row in existing} - {job['asset'] for job in jobs}:
        raise ValueError('unexpected_existing_profile_membership')
    bindings = {row[0]: row[1:] for row in db.execute('''
        SELECT p.asset,p.source_version,b.binding_digest
        FROM household_video_index.partition_data p
        JOIN household_video_index.provenance_data b USING (asset)
    ''').fetchall()}
    rows = []
    for job in jobs:
        asset, version = job['asset'], job['source_version']
        binding = bindings.get(asset)
        reference = job.get('evidence_manifest')
        reason = None
        if job['state'] not in ('complete', 'reused'):
            reason = 'native_' + job['state']
        elif not reference or not pathlib.Path(reference).is_file():
            reason = 'missing_manifest_custody'
        elif not any(stage['reference'] == reference for stage in stages.get((asset, version), [])):
            reason = 'native_stage_binding_missing'
        elif not binding or (job.get('source_content_sha256') and
                             job['source_content_sha256'] != binding[0]):
            reason = 'native_pg_binding_not_ready'
        rows.append((profile, asset, version, *(binding or (None, None)),
                     'blocked' if reason else 'pending',
                     reason or 'needs_native_preparation', time.time()))
    with db.cursor() as cursor:
        cursor.executemany(f'''
            INSERT INTO {schema}.rough_campaign_sources
                (profile,asset,source_version,source_sha256,binding_digest,status,reason,updated)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (profile,asset) DO NOTHING
        ''', rows)

with database() as db:
    db.execute('SET TRANSACTION READ ONLY')
    counts = db.execute(f'''
        SELECT status, reason, count(*) FROM {schema}.rough_campaign_sources
        WHERE profile=%s GROUP BY status,reason ORDER BY status,reason
    ''', (profile,)).fetchall()
    registered = {row[0]: row[1] for row in db.execute(f'''
        SELECT asset,source_version FROM {schema}.rough_campaign_sources WHERE profile=%s
    ''', (profile,)).fetchall()}
if {job['asset']: job['source_version'] for job in jobs} != registered:
    raise ValueError('registered_inventory_version_mismatch')
print(json.dumps({'profile': profile, 'source_versions_verified': len(registered),
                  'dispositions': counts, 'observed': time.time()}))
"""


def main() -> None:
    """Persist inventory and verify the committed source identities."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--expected-count', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    configuration = json.loads(args.plan.read_bytes())['transport_config']
    receipt = remote('pumped-piglet', REGISTER, {
        'server_script': configuration['server_script'],
        'profile': PROFILE,
        'expected_count': args.expected_count,
    })
    seal(args.output, encoded(receipt))
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
