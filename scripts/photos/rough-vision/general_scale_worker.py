"""One independently claimed chunk/summary through Daft's native retry execution.

Retry identity is frozen before Daft starts. A provider-start replay reconciles
saved output or holds; it never launches the external request a second time.
The server owns task state and publication. This finite runner is not a daemon.
"""
import argparse
import base64
import json
from pathlib import Path
import socket
import time

import daft
from enrichment_client import session, close_sessions
from enrichment_repository import digest, encoded
from general_scale_telemetry import GeneralScaleTelemetry
from rollout_io import pin, seal


def execute(plan_path: str) -> str:
    plan=json.loads(Path(plan_path).read_bytes());root=Path(plan['output'])
    client=session(plan['config'],plan['release'])
    clock=GeneralScaleTelemetry(root/'telemetry',plan['profile'],plan['physical_host'],'Daft / ChatGPT Luna client')
    task=None
    try:
        with clock.span('Describe video chunk' if plan['kind']=='general_chunk' else 'Describe whole video',
                        carrier=plan.get('trace_context')) as span:
            with clock.span('Claim chunk or summary'):
                response=client.call('claim',owner=plan['owner'],kind=plan['kind'],claim_id=plan['claim_id'],
                                     lease_seconds=1200,trace_context=clock.carrier())
                task=response['result']
            if task is None:return json.dumps({'status':'no_eligible_work'})
            if not task['current_attempt']:
                return json.dumps({'status':'held','reason':'replaced_attempt','task':task['id']})
            if task['status']=='complete':
                return json.dumps({'status':'recovered_completion','receipt':task['attempt_receipt']['publication']})
            seal(root/'task.json',encoded({k:v for k,v in task.items() if k not in
                ('replayed_claim','status','deadline','attempt_receipt')}))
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
    # This is framework retry, not a hand-written retry/backoff loop. The fixed
    # plan/claim IDs above make re-execution safe at the external-effect boundary.
    @daft.func(return_dtype=daft.DataType.string(),max_retries=2,on_error='raise',use_process=False)
    def run(path: str) -> str:return execute(path)
    try:
        frame=daft.from_pylist([{'plan':str(args.plan.resolve())}])
        print(json.dumps(frame.select(run(frame['plan']).alias('result')).to_arrow().to_pylist()))
    finally:close_sessions()


if __name__=='__main__':main()
