"""Explicit end-to-end verification of independent saved chunk and video results."""
import argparse,json,subprocess,time
from pathlib import Path
from enrichment_client import Client
from enrichment_repository import encoded
from rollout_io import seal,pin
from read_general_trace import ident

def main():
 p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--release',type=Path,required=True)
 p.add_argument('--workers',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
 plan=json.loads(args.plan.read_bytes());release=json.loads(args.release.read_bytes());outcomes=[]
 for name in ('chunk-1','chunk-2','summary'):
  folder=args.workers/name
  if (folder/'outcome.json').exists():item=json.loads((folder/'outcome.json').read_bytes())
  else:
   capture=json.loads((folder/'execution-001/execution.json').read_bytes())
   if capture['exit']!=0:raise ValueError('worker_failed')
   line=next(line for line in reversed(capture['stdout'].splitlines()) if line.startswith('[{"result":'))
   item=json.loads(json.loads(line)[0]['result'])
  if item['status']!='complete':raise ValueError('worker_not_complete')
  outcomes.append((name,item))
 rows=[]
 with Client(plan['transport_config'],release) as client:
  for name,item in outcomes:
   response=client.call('read',operation_id=item['publication']['run']);query=response['result']
   if len(query['results'])!=2 or any(r['video_id']!=item['asset'] or not r['source_current'] for r in query['results']):raise ValueError('query_source_scope')
   generic=next(r for r in query['results'] if r['model']=='linked_generic_v1')
   if (generic['chunk_id'] is None)!=(name=='summary'):raise ValueError('typed_chunk_or_video')
   seal(args.output/(name+'-readback.json'),encoded(response))
   rows.append({'name':name,'run':item['publication']['run'],'asset':item['asset'],'physical_host':item['physical_host'],
       'query_sha256':pin(args.output/(name+'-readback.json')),'trace_id':item['trace_id'],'results':len(query['results'])})
  seal(args.output/'delivery.json',encoded(client.call('flush_traces')))
 traces=[]
 for tid in sorted({i['trace_id'] for i in rows}):
  route='/api/v1/namespaces/monitoring/services/http:photo-tempo:3200/proxy/api/traces/'+tid
  run=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'get','--raw',route],capture_output=True,text=True,timeout=30)
  if run.returncode:
   seal(args.output/('trace-error-'+str(time.time_ns())+'.json'),encoded({'trace':tid,'exit':run.returncode,'stderr':run.stderr}))
   raise RuntimeError(run.stderr.strip())
  raw=json.loads(run.stdout);spans={};hosts=set()
  for group in raw.get('batches',raw.get('resourceSpans',[])):
   for attr in group.get('resource',{}).get('attributes',[]):
    if attr['key']=='host.name':hosts.add(attr['value'].get('stringValue'))
   for scope in group.get('scopeSpans',group.get('instrumentationLibrarySpans',[])):
    for span in scope['spans']:
     key=ident(span['spanId'])
     if key in spans and spans[key]!=span:raise ValueError('conflicting_trace_span')
     spans[key]=span
  names={s['name'] for s in spans.values()}
  if not {'Luna request','Save bound description','Save chunk or video summary'}<=names:raise ValueError('pipeline_trace_missing')
  seal(args.output/(tid+'.json'),encoded(raw))
  traces.append({'trace_id':tid,'unique_spans':len(spans),'hosts':sorted(hosts),'names':sorted(names),
    'missing_parent_ids':sorted({ident(s['parentSpanId']) for s in spans.values() if s.get('parentSpanId')}-set(spans)),
    'sha256':pin(args.output/(tid+'.json'))})
 result={'observed':time.time(),'items':rows,'traces':traces,'unique_videos':len({i['asset'] for i in rows}),
     'completed_chunks':2,'completed_video_summaries':1,'new_model_calls_in_verification':0}
 seal(args.output/'summary.json',encoded(result));print(json.dumps(result))

if __name__=='__main__':main()
