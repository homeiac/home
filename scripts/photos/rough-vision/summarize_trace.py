"""Summarize measured inclusive spans, deduplicating OTLP delivery retries."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import statistics
from rollout_io import seal,pin
from rollout_contract import encoded

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('trace',type=Path);a=p.parse_args();raw=json.loads(a.trace.read_bytes());unique={};total=0
 for batch in raw.get('batches',raw.get('resourceSpans',[])):
  for scope in batch.get('scopeSpans',batch.get('instrumentationLibrarySpans',[])):
   for span in scope['spans']:
    total+=1;key=(span['traceId'],span['spanId'])
    if key in unique and unique[key]!=span:raise ValueError('conflicting_duplicate_span')
    unique[key]=span
 groups=defaultdict(list)
 for span in unique.values():groups[span['name']].append((int(span['endTimeUnixNano'])-int(span['startTimeUnixNano']))/1e9)
 result={'input_sha256':pin(a.trace),'raw_spans':total,'unique_spans':len(unique),'duplicate_deliveries':total-len(unique),
  'basis':'actual inclusive span durations; nested/parallel sums are not pipeline elapsed or exclusive self time',
  'stages':{k:{'count':len(v),'inclusive_total_seconds':sum(v),'max_seconds':max(v),'median_seconds':statistics.median(v)} for k,v in sorted(groups.items())}}
 seal(a.trace.with_name('timing-summary.json'),encoded(result));print(json.dumps(result,indent=2))
