"""Daft stage execution over the existing PostgreSQL queue, on any signed-in host.

No host assignment table or custom distributed lock. PostgreSQL claims and leases
own work; Daft retries reuse a sealed plan/claim ID. Native services own process
lifetime. Provider replies remain on the worker's persistent storage for recovery.
"""
import argparse
import json
from pathlib import Path
import time
from uuid import uuid4

import daft
from enrichment_client import session,close_sessions
from enrichment_repository import encoded
from general_scale_worker import execute
from rollout_io import seal


def main(path: Path) -> None:
    """Drain independent stages, resuming the same active attempt after restart."""
    plan=json.loads(path.read_bytes());root=Path(plan['output']);root.mkdir(parents=True,exist_ok=True)
    active=root/'active.json'

    @daft.func(return_dtype=daft.DataType.string(),use_process=False,max_retries=2)
    def stage(path: str) -> str:
        return execute(path)

    try:
        while True:
            if active.exists():
                attempt=json.loads(active.read_bytes())
            else:
                attempt={'id':uuid4().hex}
                # Exactly one native service per owner; this is a recovery pointer,
                # not cross-host ownership. The PostgreSQL lease is authoritative.
                seal(active,encoded(attempt))
            folder=root/'attempts'/attempt['id'];folder.mkdir(parents=True,exist_ok=True)
            found=False
            for kind in plan.get('stage_kinds',('general_video','general_chunk','general_backfill')):
                unit=folder/kind;unit.mkdir(parents=True,exist_ok=True)
                child={**plan,'kind':kind,'claim_id':attempt['id']+'-'+kind,'output':str(unit)}
                child.pop('backfill_fleet',None)
                child_path=unit/'plan.json';seal(child_path,encoded(child))
                outcome=unit/'stage-result.json'
                if outcome.exists():
                    result=json.loads(outcome.read_bytes())
                else:
                    try:
                        rows=daft.from_pylist([{'plan':str(child_path)}]).select(stage(daft.col('plan')).alias('result')).to_arrow().to_pylist()
                        result=json.loads(rows[0]['result'])
                    except daft.exceptions.DaftCoreException as exc:
                        # Preserve the exact attempt for explicit saved-response
                        # reconciliation; never mint a replacement model request.
                        result={'status':'held','error':type(exc).__name__}
                    seal(outcome,encoded(result))
                if result['status']=='no_eligible_work':continue
                found=True
                if kind in ('general_chunk','general_video') and result['status'] in ('complete','recovered_completion'):
                    if not (unit/'join.json').exists():
                        client=session(plan['config'],plan['release']);client.response_timeout=180
                        joined=client.call('join',asset=result['asset'])['result']
                        seal(unit/'join.json',encoded(joined))
                print(json.dumps({'host':plan['physical_host'],'stage':kind,**result}),flush=True)
                break
            seal(folder/'iteration-complete.json',encoded({'found':found}))
            active.unlink()
            if not found and plan['release'].get('incremental_summaries'):
                client = session(plan['config'], plan['release'])
                client.response_timeout = 180
                if client.call('reconcile_summary')['result']:
                    continue
            if not found and plan.get('exit_when_idle'):
                return
            if not found:time.sleep(5)
    finally:close_sessions()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('plan',type=Path)
    main(parser.parse_args().plan)
