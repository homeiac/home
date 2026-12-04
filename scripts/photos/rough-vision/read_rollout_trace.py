"""Verify an actual retained task trace from Tempo without repeating inference."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
from rollout_contract import encoded
from rollout_io import seal,pin

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--attempt',type=Path,required=True);a=p.parse_args();root=a.attempt
 result=root/('prepared.json' if (root/'prepared.json').exists() else 'result.json');data=json.loads(result.read_bytes());trace=data['trace_id']
 route='/api/v1/namespaces/monitoring/services/http:photo-tempo:3200/proxy/api/traces/'+trace
 r=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s','get','--raw',route],capture_output=True,text=True,timeout=30)
 if r.returncode:raise RuntimeError(r.stderr)
 raw=json.loads(r.stdout);groups=raw.get('batches',raw.get('resourceSpans',[]));spans=[s for b in groups for g in b.get('scopeSpans',b.get('instrumentationLibrarySpans',[])) for s in g['spans']]
 names={s['name'] for s in spans};expected={'pipeline.prepare','pose.predict_and_gpu_sync','tracking.camera_motion_and_association','clips.baseline_windows'} if result.name=='prepared.json' else {'pipeline.enrich','enrichment.provider_request','enrichment.bind_claims'}
 if not expected<=names:raise ValueError('missing_actual_stage_spans:'+str(expected-names))
 dest=root/'trace-readbacks'/str(time.time_ns());seal(dest/'tempo.json',encoded(raw))
 summary={'trace_id':trace,'result_sha256':pin(result),'span_count':len(spans),'span_names':sorted(names),'observed':time.time(),'tempo_sha256':pin(dest/'tempo.json'),
 'parents':sum(bool(s.get('parentSpanId')) for s in spans),'roots':sum(not s.get('parentSpanId') for s in spans),'counts':data.get('counts'),'samples':len(data.get('samples',[])),
 'tracks':len({r['track'] for r in data.get('observations',[])}),'clips':len(data.get('clips',[])),'conv2d_devices':data.get('conv2d_devices')}
 seal(dest/'summary.json',encoded(summary));print(json.dumps(summary,indent=2))
