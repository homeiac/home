"""Read committed library progress and verify the selected Piglet pod worker."""
import argparse
import json
from pathlib import Path
import subprocess

from enrichment_client import remote
from enrichment_repository import encoded
from rollout_io import seal


READ = r"""
from collections import Counter
import hashlib, json, pathlib, sys, time
p = json.load(sys.stdin)
sys.path.insert(0, str(pathlib.Path(p['server_script']).parent))
import rollout_store as store
database, _ = store.native()
profile = 'general-daft-library-v1'
with database() as db:
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    counts = db.execute(f'''SELECT status,count(*) FROM {store.SCHEMA}.rough_campaign_sources
                         WHERE profile=%s GROUP BY status ORDER BY status''', (profile,)).fetchall()
    tasks = db.execute(f'''SELECT t.kind,t.status,count(*) FROM {store.SCHEMA}.rough_tasks t
                        WHERE profile=%s GROUP BY t.kind,t.status ORDER BY 1,2''', (profile,)).fetchall()
    workers = db.execute(f'''SELECT t.owner,t.status,a.receipt->>'physical_host',count(*)
                          FROM {store.SCHEMA}.rough_tasks t
                          JOIN {store.SCHEMA}.rough_attempts a ON a.lease=t.lease
                          WHERE profile=%s AND t.status IN ('running','complete')
                          GROUP BY 1,2,3 ORDER BY 1,2,3''', (profile,)).fetchall()
    prepared = db.execute(f'''
        SELECT t.asset,a.receipt->'preparation'->'summary'->>'parent',
               a.receipt->'preparation'->>'parent_digest'
        FROM {store.SCHEMA}.rough_tasks t
        JOIN {store.SCHEMA}.rough_attempts a ON a.lease=t.lease
        WHERE profile=%s AND kind='general_prepare' AND t.status='complete'
        ORDER BY t.updated DESC LIMIT 20
    ''', (profile,)).fetchall()
tracking = Counter()
for asset, path, digest in prepared:
    raw = pathlib.Path(path).read_bytes()
    packet = json.loads(raw)
    if packet['asset'] != asset or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('prepared_parent_identity')
    tracking[packet['tracking']['method']] += 1
print(json.dumps({'checked_at': time.time(), 'sources':counts,'tasks':tasks,'workers':workers,
                  'recent_preparation_tracking':tracking}))
"""


def main() -> None:
    """Use a fresh DB transaction and compare the selected pod process identity."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--launch', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_bytes())
    launch = json.loads((args.launch / 'deployment.json').read_bytes())
    worker = json.loads((args.launch / 'detached.json').read_bytes())
    receipt = remote('pumped-piglet', READ, {'server_script':plan['config']['server_script']})
    command = ['kubectl','--kubeconfig',str(Path.home() / 'kubeconfig'),'-n','claudecodeui']
    uid = subprocess.check_output(command + ['get','pod',launch['pod'],'-o','jsonpath={.metadata.uid}'],
                                  text=True, timeout=10)
    if uid != launch['pod_uid']:
        raise ValueError('piglet_worker_pod_replaced')
    process = subprocess.run(command + ['exec',launch['pod'],'-c','implementer','--','cat',
                                        f"/proc/{int(worker['pid'])}/cmdline"],
                             capture_output=True, timeout=10)
    receipt['detached_worker_running'] = (process.returncode == 0 and
                                          launch['root'].encode() in process.stdout)
    seal(args.output, encoded(receipt))
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    main()
