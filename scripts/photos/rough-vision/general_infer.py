"""Finite Daft enrichment using the existing subscription adapter and real SDK spans."""
import argparse,importlib.util,json,sys,time
from pathlib import Path
import daft
from rollout_io import seal,pin
from rollout_contract import encoded
from rollout_telemetry import Telemetry,Journal
from subscription_adapter import run as provider_run
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.resources import Resource

class GeneralTelemetry(Telemetry):
 def __init__(self,root):
  self.root=root;self.backend='chatgpt/luna';self.provider=TracerProvider(resource=Resource.create({'service.name':'video-generic-thin-slice','workload.name':'general-video-rough','workload.run.id':'general-thin-slice-v1','workload.backend':self.backend}))
  self.journal=Journal(root/'spans.sqlite3');self.provider.add_span_processor(SimpleSpanProcessor(self.journal));self.tracer=self.provider.get_tracer('video.generic','1')

def execute(path):
 root=Path(path).resolve();clock=GeneralTelemetry(root/'telemetry');failure=None
 try:
  with clock.span('pipeline.enrich') as span:
   seal(root/'runner.py',Path(__file__).read_bytes());seal(root/'provider_adapter.py',Path(__file__).with_name('subscription_adapter.py').read_bytes())
   if (root/'request.json').exists():raise ValueError('existing_request_no_automatic_resubmission')
   with clock.span('enrichment.provider_request',model_requested='gpt-6-luna'):provider_run(root)
   with clock.span('enrichment.bind_claims'):
    spec=importlib.util.spec_from_file_location('frozen_generic_binding',root/'binding.py');binding=importlib.util.module_from_spec(spec);spec.loader.exec_module(binding)
    projection=binding.project(json.loads((root/'answer.json').read_bytes()),json.loads((root/'input.json').read_bytes()))
    seal(root/'projection.json',encoded(projection))
   result={'trace_id':format(span.get_span_context().trace_id,'032x'),'projection_sha256':pin(root/'projection.json'),'result_sha256':pin(root/'result.json'),'observed':time.time(),'role_only_calls':0}
   seal(root/'execution.json',encoded(result))
  return result
 except BaseException as exc:failure=type(exc).__name__;raise
 finally:seal(root/f'telemetry-delivery-{time.time_ns()}.json',encoded({**clock.flush(),'operation_error':failure}))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root');a=p.parse_args()
 @daft.func(return_dtype=daft.DataType.string())
 def run(root:str)->str:return json.dumps(execute(root))
 frame=daft.from_pylist([{'root':a.root}]);print(json.dumps(frame.select(run(frame['root']).alias('result')).to_arrow().to_pylist()))
