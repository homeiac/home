"""One independently claimed chunk/summary through Daft's native retry execution.

Retry identity is frozen before Daft starts. A provider-start replay reconciles
saved output or holds; it never launches the external request a second time.
The server owns task state and publication. This finite runner is not a daemon.
"""
import argparse
import base64
import fcntl
from itertools import count
import json
from pathlib import Path
import time
from uuid import uuid4

import daft
from enrichment_client import session, close_sessions
from enrichment_repository import digest, encoded
from general_scale_telemetry import GeneralScaleTelemetry
from rollout_io import pin, seal


def execute(plan_path: str) -> str:
    plan=json.loads(Path(plan_path).read_bytes());root=Path(plan['output'])
    if plan['kind']=='general_backfill':
        client=session(plan['config'],plan['release']);client.response_timeout=180
        identity=plan['profile'].startswith('general-identity-backfill-')
        clock=GeneralScaleTelemetry(root/'telemetry',plan['profile'],plan['physical_host'],
                                    'Daft / identity catch-up' if identity else 'Daft / GPS backfill intake')
        try:
            with clock.span('Attach saved Immich identities' if identity else 'Check GPS and prepare backfill chunks'):
                result=client.call('backfill_step',owner=plan['owner'],claim_id=plan['claim_id'],trace_context=clock.carrier())['result']
            seal(root/'outcome.json',encoded(result))
            return json.dumps(result)
        finally:clock.flush()
    if plan.get('recover_only') and not (root/'provider'/'result.json').is_file():
        raise ValueError('saved_provider_result_required')
    client=session(plan['config'],plan['release'])
    clock=GeneralScaleTelemetry(root/'telemetry',plan['profile'],plan['physical_host'],'Daft / ChatGPT Luna client')
    task=None
    try:
        with clock.span('Describe video chunk' if plan['kind']=='general_chunk' else 'Describe whole video',
                        carrier=plan.get('trace_context')) as span:
            with clock.span('Claim chunk or summary'):
                response=client.call('claim',owner=plan['owner'],kind=plan['kind'],claim_id=plan['claim_id'],
                                     lease_seconds=1200,task_id=plan.get('task_id'),trace_context=clock.carrier())
                task=response['result']
            if task is None:return json.dumps({'status':'no_eligible_work'})
            if not task['current_attempt']:
                return json.dumps({'status':'held','reason':'replaced_attempt','task':task['id']})
            if task['status']=='complete':
                return json.dumps({'status':'recovered_completion','asset':task['asset'],'task':task['id'],
                                   'receipt':task['attempt_receipt']['publication']})
            seal(root/'task.json',encoded({k:v for k,v in task.items() if k not in
                ('replayed_claim','status','deadline','attempt_receipt')}))
            if (task['payload'].get('summary_revision') or {}).get('mode') == 'carry':
                with clock.span('Save coverage without a prose rewrite'):
                    result = client.call('finish_coverage', task=task, host=plan['physical_host'],
                                         trace_context=clock.carrier())['result']
                seal(root/'publication.json', encoded(result))
                outcome = {'status':'complete','publication':result,'task':task['id'],
                           'asset':task['asset'],'physical_host':plan['physical_host'],
                           'engine':'Daft','provider_seconds':0}
                seal(root/'outcome.json', encoded(outcome))
                return json.dumps(outcome)
            with clock.span('Read prepared evidence views'):
                packet=client.call('packet',task=task,trace_context=clock.carrier())['result']
                attempt=root/'provider'
                for name,data in packet['files'].items():
                    if Path(name).name!=name:raise ValueError('packet_file_name')
                    seal(attempt/name,base64.b64decode(data,validate=True))
            if not (attempt/'result.json').exists():
                if (attempt/'request.json').exists():
                    return json.dumps({'status':'held','reason':'provider_outcome_unknown','task':task['id']})
                with clock.span('Record provider request start'):
                    start=client.call('provider_start',task=task,provider_request_digest=packet['provider_request_digest'],
                                      host=plan['physical_host'],trace_context=clock.carrier())['result']
                if not start['may_execute']:
                    return json.dumps({'status':'held','reason':start['reason'],'task':task['id']})
                with clock.span('Luna request',model_requested='gpt-6-luna'):
                    from subscription_adapter import run
                    seal(attempt/'provider_adapter.py',Path(__file__).with_name('subscription_adapter.py').read_bytes())
                    run(attempt)
            provider=json.loads((attempt/'result.json').read_bytes())
            if provider['exit']!=0:
                return json.dumps({'status':'held','reason':'provider_failed_retained_no_resubmit','task':task['id']})
            with clock.span('Save bound description'):
                request_bytes=(attempt/'request.json').read_text()
                publication=client.call('finish',task=task,provider=provider,
                    provider_request_digest=packet['provider_request_digest'],
                    answer_bytes=(attempt/'answer.json').read_text(),executed_request=json.loads(request_bytes),
                    executed_request_bytes=request_bytes,events_bytes=(attempt/'events.jsonl').read_text(),
                    stderr_bytes=(attempt/'stderr.txt').read_text(),trace_context=clock.carrier())
                seal(root/'publication.json',encoded(publication['result']))
            result={'status':'complete','publication':publication['result'],'task':task['id'],
                    'asset':task['asset'],'trace_id':format(span.get_span_context().trace_id,'032x'),
                    'physical_host':plan['physical_host'],'engine':'Daft','provider_seconds':provider['seconds']}
            seal(root/'outcome.json',encoded(result))
            return json.dumps(result)
    except Exception as exc:
        if task:
            try:
                session(plan['config'],plan['release']).call('report_error',task=task,error_type=type(exc).__name__,trace_context=clock.carrier())
            except Exception as report_error:
                seal(root/f'error-report-failed-{time.time_ns()}.json',encoded({'operation_error':type(exc).__name__,'report_error':type(report_error).__name__}))
        raise
    finally:
        seal(root/f'trace-delivery-{time.time_ns()}.json',encoded(clock.flush()))


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument('plan',type=Path);args=parser.parse_args()
    if json.loads(args.plan.read_bytes()).get('backfill_manifest'):
        from run_video_backfill import main as backfill
        backfill(args.plan)
        return
    # This is framework retry, not a hand-written retry/backoff loop. The fixed
    # plan/claim IDs above make re-execution safe at the external-effect boundary.
    @daft.func(return_dtype=daft.DataType.string(),max_retries=2,on_error='raise',use_process=False)
    def run(path: str) -> str:return execute(path)
    def run_plan(path: Path) -> dict:
        frame = daft.from_pylist([{'plan': str(path.resolve())}])
        output = frame.select(run(frame['plan']).alias('result')).to_arrow().to_pylist()
        return json.loads(output[0]['result'])

    try:
        plan = json.loads(args.plan.read_bytes())
        if plan.get('refresh_asset'):
            root=Path(plan['output']);root.mkdir(parents=True,exist_ok=True)
            refresh_lock=(root/'refresh.lock').open('a')
            fcntl.flock(refresh_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            client=session(plan['config'],plan['release'])
            client.response_timeout=180
            if (root/'refresh-complete.json').exists():
                receipt=json.loads((root/'refresh-complete.json').read_bytes())
                client.call('read',operation_id='general-'+receipt['summary_task'])
                print(json.dumps({'status':'already_complete','new_model_calls':0}),flush=True)
                return
            admission=client.call('refresh_native',asset=plan['refresh_asset'],refresh_id=plan['refresh_id'])['result']
            seal(root/'admission.json',encoded(admission))
            results=[]
            for tid in admission['preparation']['child_ids']:
                path=root/tid/'plan.json'
                seal(path,encoded({**plan,'kind':'general_chunk','task_id':tid,'claim_id':tid,'output':str(root/tid)}))
                result=run_plan(path);results.append(result)
                print(json.dumps(result),flush=True)
                if result['status'] not in ('complete','recovered_completion'):
                    raise RuntimeError('refresh_chunk_incomplete')
            joined=client.call('join',asset=plan['refresh_asset'],final_only=True)['result']
            if joined is None:raise ValueError('refresh_children_not_terminal')
            tid=joined['task'];path=root/tid/'plan.json'
            seal(path,encoded({**plan,'kind':'general_video','task_id':tid,'claim_id':tid,'output':str(root/tid)}))
            result=run_plan(path);results.append(result)
            if result['status'] not in ('complete','recovered_completion'):
                raise RuntimeError('refresh_video_incomplete')
            seal(root/'refresh-complete.json',encoded({'asset':plan['refresh_asset'],'results':results,'summary_task':tid}))
            print(json.dumps({'status':'refresh_complete','chunks':len(results)-1,'summary_task':tid}),flush=True)
            return
        max_tasks = plan.get('drain_max_tasks', 1)
        if max_tasks is not None and (not isinstance(max_tasks, int) or max_tasks < 1):
            raise ValueError('positive_task_limit_required')
        if max_tasks == 1:
            print(json.dumps([{'result': json.dumps(run_plan(args.plan))}]), flush=True)
            return
        root = Path(plan['output'])
        lock = None
        if max_tasks is None:
            lock_root = root.parents[1] / 'locks'
            lock_root.mkdir(parents=True, exist_ok=True)
            lock = (lock_root / (digest([plan['profile'], plan['owner']]) + '.lock')).open('a')
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if plan.get('backfill_fleet'):
            from run_backfill_fleet import main as fleet
            fleet(args.plan)
            return
        if plan.get('intake_only'):
            while True:
                try:
                    client = session(plan['config'], plan['release'])
                    work = client.call('ready_work')['result']
                    # Keep two queued tasks per active worker. Recheck on every
                    # intake so a quiet library does not generate unused pages.
                    target = max(2, 2*work['active_workers'])
                    if work['pending'] < target:
                        result = client.call('admit_native', lane=plan.get('native_intake_lane'))['result']
                        if result:
                            print(json.dumps({'status':'prefill','asset':result['asset'],
                                'blocked':result.get('blocked'),
                                'clip_count':len(result.get('preparation',{}).get('child_ids',[])),
                                'pending_before':work['pending'],'target':target}),flush=True)
                            continue
                except (RuntimeError, OSError, ValueError, TimeoutError) as exc:
                    print(json.dumps({'status':'prefill_error','type':type(exc).__name__}),flush=True)
                time.sleep(5)
        for _ in (count() if max_tasks is None else range(max_tasks)):
            attempt = str(uuid4())
            attempt_root = root / attempt
            path = attempt_root / 'plan.json'
            seal(path, encoded({**plan, 'output': str(attempt_root), 'claim_id': attempt}))
            try:
                result = run_plan(path)
            except daft.exceptions.DaftCoreException as exc:
                if max_tasks is not None:
                    raise
                seal(attempt_root/'daft-failure.json',
                     encoded({'type':type(exc).__name__, 'observed':time.time()}))
                print(json.dumps({'status':'attempt_error','attempt':attempt}), flush=True)
                time.sleep(5)
                continue
            print(json.dumps(result), flush=True)
            if result['status'] == 'no_eligible_work':
                if plan.get('admit_native_when_empty'):
                    client = session(plan['config'], plan['release'])
                    admission = client.call('admit_native')['result']
                    if admission is not None:
                        if admission.get('blocked'):
                            print(json.dumps({'status': 'native_blocked', 'asset': admission['asset'],
                                              'reason': admission['blocked']}), flush=True)
                        else:
                            print(json.dumps({'status': 'native_prepared', 'asset': admission['asset'],
                                              'chunks': len(admission['preparation']['child_ids'])}), flush=True)
                        continue
                if max_tasks is None:
                    time.sleep(15)
                    continue
                break
            if result['status'] not in ('complete','recovered_completion'):
                continue
            client = session(plan['config'], plan['release'])
            asset = result['asset']
            for summary_number in count():
                joined = client.call('join', asset=asset)['result']
                if joined is None:
                    break
                # Each summary revision has a separate durable task and Daft retry boundary.
                summary_root = attempt_root / f'summary-{summary_number}'
                summary = summary_root / 'plan.json'
                seal(summary, encoded({**plan, 'kind': 'general_video', 'task_id': joined['task'],
                                      'output': str(summary_root), 'claim_id': joined['task']}))
                revision = run_plan(summary)
                print(json.dumps(revision), flush=True)
                if revision['status'] not in ('complete', 'recovered_completion') or joined.get('final', True):
                    break
    finally:
        close_sessions()


if __name__=='__main__':main()
