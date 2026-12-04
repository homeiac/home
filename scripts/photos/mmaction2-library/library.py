"""Serial server-owned Daft source dispatch over the existing native inventory."""
from collections import Counter
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

from publish_result import publish, durable
from source_inputs import database, native_snapshot
from run_canary import main as infer_source
from runtime_archive import ensure


def prepare_table() -> None:
    with database() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS household_video_action_sources (
            asset text PRIMARY KEY,source_version text NOT NULL,native_state text NOT NULL,
            status text NOT NULL,reason text,run_path text,result_digest text,
            queued_at double precision NOT NULL,updated_at double precision NOT NULL)''')


def inventory() -> list[dict]:
    """Every native job remains in the denominator, including withheld inputs."""
    jobs, _ = native_snapshot()
    now = time.time()
    with database() as db:
        for job in jobs:
            state = 'pending' if job['state'] in ('complete', 'reused') else 'blocked_'+job['state']
            db.execute('''INSERT INTO household_video_action_sources(asset,source_version,native_state,status,queued_at,updated_at)
                VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(asset) DO UPDATE SET
                source_version=excluded.source_version,native_state=excluded.native_state,
                status=CASE WHEN household_video_action_sources.source_version<>excluded.source_version
                       OR household_video_action_sources.native_state<>excluded.native_state THEN excluded.status
                       ELSE household_video_action_sources.status END,
                run_path=CASE WHEN household_video_action_sources.source_version<>excluded.source_version THEN NULL ELSE household_video_action_sources.run_path END,
                result_digest=CASE WHEN household_video_action_sources.source_version<>excluded.source_version THEN NULL ELSE household_video_action_sources.result_digest END,
                updated_at=CASE WHEN household_video_action_sources.source_version<>excluded.source_version
                       THEN excluded.updated_at ELSE household_video_action_sources.updated_at END''',
                (job['asset'], job['source_version'], job['state'], state, now, now))
        # A current published receipt, not process completion, establishes action output.
        db.execute('''UPDATE household_video_action_sources s SET status='evidence_persisted',result_digest=r.digest,
            reason=NULL FROM household_video_current_actions r WHERE s.asset=r.asset AND s.source_version=r.source_version''')
    return jobs


def update(asset: str, status: str, reason=None, run=None, result=None) -> None:
    with database() as db:
        db.execute('''UPDATE household_video_action_sources SET status=%s,reason=%s,
            run_path=COALESCE(%s,run_path),result_digest=COALESCE(%s,result_digest),updated_at=%s WHERE asset=%s''',
            (status, reason, str(run) if run else None, result, time.time(), asset))


def main(root: Path) -> None:
    config = json.loads((root/'config.json').read_bytes())
    lock = (root/'dispatch.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    prepare_table()
    code = Path(__file__).parent
    profile_files = {name: (code/name).read_text() for name in
        ('run_pipeline.py', 'contracts.py', 'daft_stage.py', 'source_inputs.py', 'run_canary.py')}
    profile = hashlib.sha256(json.dumps(profile_files, sort_keys=True).encode()).hexdigest()
    while True:
        jobs = inventory()
        with database() as db:
            states = {a: (s, t, p) for a, s, t, p in db.execute('SELECT asset,status,updated_at,run_path FROM household_video_action_sources')}
        for job in jobs:
            status, updated, previous = states[job['asset']]
            if status == 'evidence_persisted' or job['state'] not in ('complete', 'reused'):
                continue
            if status in ('failed', 'blocked_custody', 'blocked_binding') and time.time()-updated < 3600:
                continue
            folder = Path(previous) if previous else root/'runs'/(str(time.time_ns())+'-'+job['asset'])
            folder.mkdir(parents=True, exist_ok=True)
            if not (folder/'code').exists():
                shutil.copytree(code, folder/'code')
            if not (folder/'packet.json').exists():
                durable(folder/'packet.json', {'profile': profile, 'runtime_root': config['runtime_root'], 'asset': job['asset']})
            update(job['asset'], 'running', run=folder)
            (root/'active.json').write_text(json.dumps({'run': str(folder), 'asset': job['asset'],
                'stage': 'preparing', 'observed': time.time(), 'profile': profile}))
            try:
                # Reuse completed inference on publication retry. Interrupted execution
                # is held for reconciliation, never silently duplicated on the GPU.
                if not (folder/'result.json').exists():
                    if (folder/'execution.json').exists():
                        raise ValueError('interrupted_execution_requires_reconciliation')
                    ensure(Path(config['runtime_root']))
                    infer_source(folder)
                receipt = json.loads((folder/'result.json').read_bytes())
                if receipt['exit'] != 0:
                    raise ValueError('inference_failed')
                readback = publish(folder, folder/'publication', None, root/'openlabel-schema.json')
                update(job['asset'], 'evidence_persisted', run=folder, result=readback['result_sha256'])
                print(json.dumps({'asset': job['asset'], 'status': 'evidence_persisted', 'counts': readback['counts']}), flush=True)
            except Exception as error:
                reason = str(error)[:500]
                state = 'blocked_custody' if 'custody' in reason or 'missing_manifest' in reason else 'blocked_binding' if 'binding' in reason else 'failed'
                update(job['asset'], state, reason, run=folder)
                durable(folder/('dispatch-error-'+str(time.time_ns())+'.json'), {'observed': time.time(), 'error': type(error).__name__, 'reason': reason})
                print(json.dumps({'asset': job['asset'], 'status': state, 'reason': reason}), flush=True)
            finally:
                (root/'active.json').write_text(json.dumps({'stage': 'idle', 'observed': time.time()}))
        time.sleep(30)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
