"""Run the four-source stage successor through Daft; no provider or extraction calls."""
import argparse
import json
import sqlite3
import subprocess
import time
from pathlib import Path
import daft
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.trace import Link,SpanContext,TraceFlags
from rollout_telemetry import Telemetry,Journal
from rollout_contract import encoded
from rollout_io import seal,pin
from query_general import READ as GENERIC_READ, remote
from enrichment_stages import gather,decide,specialize,project
from publish_enrichment_stages import publish,READ
from enrichment_client import Client,session,close_sessions

class StageTelemetry(Telemetry):
    def __init__(self,root: Path):
        self.root=root;self.backend='saved-results/daft'
        self.provider=TracerProvider(resource=Resource.create({'service.name':'video-enrichment-stages',
            'workload.name':'general-video-stage-thin-slice','workload.run.id':'general-stages-v1','workload.backend':self.backend}))
        self.journal=Journal(root/'spans.sqlite3');self.provider.add_span_processor(SimpleSpanProcessor(self.journal))
        self.tracer=self.provider.get_tracer('video.enrichment.stages','1')

def execute(item: dict, policy: dict, config: dict, output: Path, client: Client, verify: bool = False) -> dict:
    root=output/item['asset'];source=Path(item['input_root']);clock=StageTelemetry(root/'telemetry');error=None
    inp=json.loads((source/'input.json').read_bytes())
    with sqlite3.connect((source/'telemetry/spans.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:
        trace,parent=db.execute("SELECT trace_id,id FROM spans WHERE name='pipeline.enrich' ORDER BY start_ns LIMIT 1").fetchone()
    link=Link(SpanContext(int(trace,16),int(parent,16),False,TraceFlags(1)))
    try:
        with clock.tracer.start_as_current_span('Video enrichment: saved thin slice',links=[link]) as span:
            trace_id=format(span.get_span_context().trace_id,'032x')
            seal(root/'input.json',(source/'input.json').read_bytes());seal(root/'policy.json',encoded(policy))
            seal(root/'generic-read.py',GENERIC_READ.encode())
            seal(root/'stage-request.json',encoded({'generic_run':item['generic_run'],'input_sha256':pin(root/'input.json'),
                 'policy_sha256':pin(root/'policy.json'),'original_trace':trace,'new_model_calls':0}))
            with clock.span('generic.reuse_published_description',original_trace=trace):
                query=remote('pumped-piglet',GENERIC_READ,{**config,'run':item['generic_run']})
                seal(root/'generic-query.json',encoded(query))
            with clock.span('baseline.read_saved_frames_poses_tracks_clips'):
                baseline={'reuse':inp['reuse'],'tracking':inp['tracking'],'coverage':inp['coverage'],'scopes':inp['scopes']}
                seal(root/'baseline-reuse.json',encoded(baseline))
                span.add_event('MMAction2 action labels unavailable',{'reason':'No newly qualified temporal action result supplied; generic output remains available.'})
            with clock.span('context.gather_existing_information'):
                context=gather(inp,query);seal(root/'context-inventory.json',encoded(context))
            with clock.span('decision.choose_specific_enrichment'):
                decisions=decide(inp,query,policy,context);seal(root/'decisions.json',encoded(decisions))
            with clock.span('specific.reuse_or_skip',mode='saved_result_reuse'):
                specific=specialize(inp,decisions);seal(root/'specific.json',encoded(specific))
            value=project(inp,query,policy);seal(root/'projection.json',encoded(value))
            with clock.span('save.publish_stage_results'):
                ack=publish(root,config,clock,client)
            if verify:
                with clock.span('query.thin_slice_verification'):
                    readback=client.call('read',operation_id=ack['run']);seal(root/'readback.json',encoded(readback))
            result={'asset':item['asset'],'trace_id':trace_id,'original_trace_id':trace,'publication':ack,
                    'query_sha256':pin(root/'readback.json') if verify else None,'projection_sha256':pin(root/'projection.json'),
                    'normal_path_repeated_publish':False,'new_model_calls':0,'scale':False,'root':str(root),'observed':time.time()}
            seal(root/'outcome.json',encoded(result));return result
    except subprocess.CalledProcessError as exc:
        error=type(exc).__name__
        seal(root/f'operation-error-{time.time_ns()}.json',encoded({'error':error,'exit':exc.returncode,'stderr':exc.stderr or ''}))
        raise RuntimeError('Remote operation failed; retained private stderr; exit '+str(exc.returncode)) from None
    except BaseException as exc:
        error=type(exc).__name__;raise
    finally:
        seal(root/'telemetry'/f'delivery-{time.time_ns()}.json',encoded({**clock.flush(),'operation_error':error}))

def run_item(raw: str, policy: dict, config: dict, output: str, release: dict, verify: bool) -> str:
    """Daft sends ordinary data; the worker obtains its local persistent client."""
    return json.dumps(execute(json.loads(raw),policy,config,Path(output),session(config,release),verify))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('plan',type=Path);parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--repository-release',required=True,type=Path)
    parser.add_argument('--verify',action='store_true',help='Explicit finite readback check, outside normal publication')
    args=parser.parse_args();plan=json.loads(args.plan.read_bytes());policy=json.loads(Path(plan['policy']).read_bytes());config=json.loads(Path(plan['config']).read_bytes())
    seal(args.output/'plan.json',args.plan.read_bytes())
    for name in ('run_enrichment_stages.py','publish_enrichment_stages.py','enrichment_client.py','enrichment_stages.py','query_general.py'):
        seal(args.output/'executed-code'/name,Path(__file__).with_name(name).read_bytes())
    seal(args.output/'repository-release.json',args.repository_release.read_bytes())
    release=json.loads(args.repository_release.read_bytes())
    try:
        @daft.func(return_dtype=daft.DataType.string())
        def run(raw:str)->str:
            import run_enrichment_stages as worker
            return worker.run_item(raw,policy,config,str(args.output),release,args.verify)
        frame=daft.from_pylist([{'item':json.dumps(item)} for item in plan['items']])
        rows=frame.select(run(frame['item']).alias('result')).to_arrow().to_pylist()
        seal(args.output/'publisher-traces.json',encoded(session(config,release).call('flush_traces')))
    finally:
        close_sessions()
    outcome={'items':[json.loads(row['result']) for row in rows],'plan_sha256':pin(args.plan),'observed':time.time(),'scale':False,'new_model_calls':0}
    seal(args.output/'outcome.json',encoded(outcome));print(json.dumps({'outcome':str(args.output/'outcome.json'),'sources':len(rows)}))
