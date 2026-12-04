"""Read actual daemon journal IDs and verify their served Tempo spans."""
import argparse
import base64
import json
from pathlib import Path
import subprocess
import sys
import time
from rollout_io import seal,pin
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
READ=r'''
import json,pathlib,sqlite3,subprocess,sys,time
p=json.load(sys.stdin);path=pathlib.Path(p['server_root'])/'telemetry/daemon/spans.sqlite3'
with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
 db.execute('PRAGMA query_only=ON')
 rows=[]
 for name in ('coordinator.video_join_scan','coordinator.video_summary_admission'):
  row=db.execute('SELECT id,trace_id,name,start_ns,end_ns,delivered FROM spans WHERE name=? AND delivered=1 AND end_ns<? ORDER BY end_ns DESC LIMIT 1',(name,time.time_ns()-5_000_000_000)).fetchone()
  if row:rows.append(row)
print(json.dumps({'spans':rows,'service':subprocess.check_output(['systemctl','show','household-video-rough','-p','MainPID','-p','ExecStart','-p','ActiveState'],text=True)}))
'''
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',required=True,type=Path);a=p.parse_args()
 data=remote('pumped-piglet',READ,json.loads(a.config.read_bytes()));out=[]
 root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/rollout/join-readbacks'/str(time.time_ns())
 for ident,trace,name,start,end,delivered in data['spans']:
  route='/api/v1/namespaces/monitoring/services/http:photo-tempo:3200/proxy/api/traces/'+trace
  r=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s','get','--raw',route],capture_output=True,text=True,timeout=30)
  if r.returncode:raise RuntimeError(r.stderr)
  raw=json.loads(r.stdout);spans=[s for batch in raw.get('batches',raw.get('resourceSpans',[])) for scope in batch.get('scopeSpans',batch.get('instrumentationLibrarySpans',[])) for s in scope['spans']]
  path=root/(trace+'.json');seal(path,encoded(raw))
  def span_id(value):
   return value.lower() if len(value)==16 and all(c in '0123456789abcdefABCDEF' for c in value) else base64.b64decode(value).hex()
  matches=[s for s in spans if span_id(s['spanId'])==ident and s['name']==name]
  if not matches:
   seal(root/'failure.json',encoded({'expected_span':ident,'trace_id':trace,'served_span_ids':[s['spanId'] for s in spans],'observed':time.time()}))
   raise ValueError('exact_daemon_span_not_served')
  out.append({'name':name,'trace_id':trace,'span_id':ident,'duration_seconds':(end-start)/1e9,'collector_acknowledged':bool(delivered),'tempo_sha256':pin(path)})
 if not out:raise ValueError('no_actual_daemon_spans')
 summary={'observed':time.time(),'service':data['service'],'verified':out,'summary_admission_observed':any(x['name']=='coordinator.video_summary_admission' for x in out)}
 seal(root/'summary.json',encoded(summary));print(json.dumps({'path':str(root),**summary},indent=2))
