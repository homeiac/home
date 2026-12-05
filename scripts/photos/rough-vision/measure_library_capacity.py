"""Measure saved video rate, provider time and queue pressure across the library."""
import argparse
import json
from pathlib import Path

from enrichment_client import remote
from enrichment_repository import encoded
from rollout_io import seal


READ = r"""
import json, pathlib, sys, time
p = json.load(sys.stdin)
sys.path.insert(0,str(pathlib.Path(p['server_script']).parent))
import rollout_store as store
database,_ = store.native()
now=time.time()
profile='general-daft-library-v1'
with database() as db:
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    tasks = db.execute(f'''
        SELECT t.kind,t.status,count(*)
        FROM {store.SCHEMA}.rough_tasks t WHERE profile=%s GROUP BY 1,2
    ''',(profile,)).fetchall()
    active = db.execute(f'''
        SELECT COALESCE(a.receipt->>'physical_host','awaiting provider'),count(DISTINCT t.owner)
        FROM {store.SCHEMA}.rough_tasks t JOIN {store.SCHEMA}.rough_attempts a ON a.lease=t.lease
        WHERE t.profile=%s AND t.status='running' AND t.deadline>%s GROUP BY 1
    ''',(profile,now)).fetchall()
    errors = db.execute(f'''
        SELECT COALESCE(a.receipt->>'physical_host','Unknown'),a.receipt->'last_error'->>'type',count(*)
        FROM {store.SCHEMA}.rough_tasks t JOIN {store.SCHEMA}.rough_attempts a ON a.lease=t.lease
        WHERE t.profile=%s AND a.updated>%s AND a.receipt ? 'last_error'
        GROUP BY 1,2
    ''',(profile,now-p['window'])).fetchall()
    recent = db.execute(f'''
        SELECT a.receipt->>'physical_host',t.kind,count(*),
               percentile_cont(.5) WITHIN GROUP (
                   ORDER BY t.updated-(a.receipt->>'provider_started_at')::float),
               percentile_cont(.95) WITHIN GROUP (
                   ORDER BY t.updated-(a.receipt->>'provider_started_at')::float)
        FROM {store.SCHEMA}.rough_tasks t JOIN {store.SCHEMA}.rough_attempts a ON a.lease=t.lease
        WHERE t.profile=%s AND t.status='complete' AND t.updated>%s
              AND a.receipt ? 'provider_started_at'
        GROUP BY 1,2 ORDER BY 1,2
    ''',(profile,now-p['window'])).fetchall()
    clips = db.execute(f'''
        SELECT count(*)
        FROM {store.SCHEMA}.rough_tasks t JOIN {store.SCHEMA}.rough_attempts a ON a.lease=t.lease
        CROSS JOIN LATERAL jsonb_array_elements(a.receipt->'preparation'->'chunks') AS c
        WHERE t.profile=%s AND t.kind='general_prepare' AND t.status='complete' AND t.updated>%s
          AND c->'payload'->>'render_host'='Still-Fawn'
    ''',(profile,now-p['window'])).fetchone()[0]
print(json.dumps({'observed':now,'window_seconds':p['window'],'task_counts':tasks,
                  'active_provider_workers':active,'recent_errors':errors,
                  'recent_by_host_kind_count_median_p95_seconds':recent,'still_fawn_clips':clips}))
"""


def main() -> None:
    """Persist one private, read-only tuning snapshot."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--window', type=int, default=60)
    args = parser.parse_args()
    config = json.loads(args.plan.read_bytes())['transport_config']
    result = remote('pumped-piglet', READ, {'server_script':config['server_script'],
                                          'window':args.window})
    seal(args.output,encoded(result))
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
