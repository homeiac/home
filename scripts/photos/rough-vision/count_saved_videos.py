"""Count saved video coverage through Piglet using read-only database access.

Credentials stay in the existing protected server-side libpq service files.
Only aggregate counts are returned; no media or private descriptions are read.

Run: python3 scripts/photos/rough-vision/count_saved_videos.py
Requires the existing Piglet SSH access. Counts cover the full registered video
inventory, not just the cricket album or every asset in Immich. Native inventory
and PostgreSQL are separate read snapshots. Result counts include revisions;
distinct_videos deduplicates them. Processing status is not evidence coverage.
"""
import json
from pathlib import Path
import sys
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote

READ = r"""
import collections, json, pathlib, re, subprocess, sys
unit = subprocess.check_output(['systemctl', 'show', 'household-mmaction-library', '-p', 'ExecStart'], text=True)
code = re.search(r'/usr/bin/python3 (\S+)/library.py', unit)[1]
sys.path.insert(0, code)
from source_inputs import database, native_snapshot
jobs, _ = native_snapshot()
result = {'native_inventory': len(jobs), 'native_states': dict(collections.Counter(j['state'] for j in jobs))}
schema = 'household_video_action_evaluation'
with database() as db:
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    db.execute("SET LOCAL statement_timeout='20s'")
    result['indexed_videos'] = db.execute('SELECT count(DISTINCT asset) FROM household_video_index.partition_data').fetchone()[0]
    result['general_inventory_states'] = db.execute(f'SELECT status,count(*) FROM {schema}.rough_campaign_sources WHERE profile=%s GROUP BY status ORDER BY status', ('general-daft-library-v1',)).fetchall()
    result['general_tasks'] = db.execute(f'SELECT kind,status,count(*) FROM {schema}.rough_tasks WHERE profile=%s GROUP BY kind,status ORDER BY kind,status', ('general-daft-library-v1',)).fetchall()
    result['current_saved_results'] = db.execute(f'''SELECT k.model,k.scope_kind,count(*),count(DISTINCT k.video_id)
        FROM {schema}.enrichment_result_keys k
        JOIN {schema}.video_versions v ON v.version_id=k.version_id
        JOIN household_video_index.partition_data n ON n.asset=k.video_id AND n.source_version=v.source_sha256
        JOIN household_video_index.provenance_data b ON b.asset=k.video_id AND b.binding_digest=v.binding_digest
        GROUP BY k.model,k.scope_kind ORDER BY k.model,k.scope_kind''').fetchall()
    result['checked_at'] = str(db.execute('SELECT current_timestamp').fetchone()[0])
result['general_inventory_states'] = [dict(zip(('status','videos'), row)) for row in result['general_inventory_states']]
result['general_tasks'] = [dict(zip(('kind','status','tasks'), row)) for row in result['general_tasks']]
result['current_saved_results'] = [dict(zip(('model','scope','result_rows','distinct_videos'), row)) for row in result['current_saved_results']]
print(json.dumps(result))
"""

if __name__ == '__main__':
    try:
        print(json.dumps(remote('pumped-piglet', READ, {}), indent=2))
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'Remote read failed').strip()) from None
