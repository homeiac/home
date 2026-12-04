"""Read actual finite-enrichment traces from Tempo; no repeated model work."""
import argparse,base64,json,sqlite3,subprocess,time
from pathlib import Path
from rollout_io import pin,seal
from rollout_contract import encoded

def ident(value):
 if not value:return ''
 return value.lower() if len(value) in (16,32) and all(c in '0123456789abcdefABCDEF' for c in value) else base64.b64decode(value).hex()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('plan',type=Path);a=p.parse_args();plan=json.loads(a.plan.read_bytes());out=a.plan.parent/'trace-readbacks'/str(time.time_ns());rows=[]
 for item in plan['items']:
  root=Path(item['root'])
  with sqlite3.connect((root/'telemetry/spans.sqlite3').resolve().as_uri()+'?mode=ro',uri=True) as db:trace,span_id=db.execute("SELECT trace_id,id FROM spans WHERE name='pipeline.enrich' ORDER BY start_ns LIMIT 1").fetchone()
  route='/api/v1/namespaces/monitoring/services/http:photo-tempo:3200/proxy/api/traces/'+trace
  result=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s','get','--raw',route],capture_output=True,text=True,timeout=30)
  if result.returncode:raise RuntimeError(result.stderr)
  raw=json.loads(result.stdout);unique={};total=0
  for batch in raw.get('batches',raw.get('resourceSpans',[])):
   for scope in batch.get('scopeSpans',batch.get('instrumentationLibrarySpans',[])):
    for span in scope['spans']:
     total+=1;key=ident(span['spanId'])
     if key in unique and unique[key]!=span:raise ValueError('conflicting_duplicate_span')
     unique[key]=span
  names={s['name'] for s in unique.values()};expected={'pipeline.enrich','enrichment.provider_request','enrichment.bind_claims','publication','publication.validate_local','publication.transfer_and_host_fsync','publication.remote_validate_commit_readback'}
  if not expected<=names or span_id not in unique:raise ValueError('missing_expected_stage_or_root')
  pubs=[s for s in unique.values() if s['name']=='publication']
  if any(ident(s.get('parentSpanId'))!=span_id for s in pubs):raise ValueError('publication_parent_binding')
  dest=out/(trace+'.json');seal(dest,encoded(raw))
  row={'asset':item['asset'],'trace_id':trace,'root_span_id':span_id,'raw_spans':total,'unique_spans':len(unique),'duplicate_deliveries':total-len(unique),'missing_parent_ids':sorted({ident(s.get('parentSpanId')) for s in unique.values() if s.get('parentSpanId')}-set(unique)),'span_names':sorted(names),'publication_attempts':len(pubs),'error_spans':sum(s.get('status',{}).get('code') in (2,'STATUS_CODE_ERROR') for s in unique.values()),'tempo_sha256':pin(dest),'observed':time.time(),'rendered_verified':False}
  rows.append(row)
 seal(out/'summary.json',encoded({'items':rows,'plan_sha256':pin(a.plan),'provider_queue_and_model_split':'unknown','basis':'actual served traces; errors and retries retained, no summed wall-time claim'}));print(json.dumps({'path':str(out/'summary.json'),'items':rows},indent=2))
