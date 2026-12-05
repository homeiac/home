"""Read fleet services, unique PostgreSQL output and observer ETA; no model calls."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from enrichment_client import remote
from enrichment_repository import encoded

READ=r"""
import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);sys.path.insert(0,p['release']['root'])
from enrichment_server import connect
from enrichment_repository import SCHEMA
with connect() as db:
 db.execute('SET TRANSACTION READ ONLY')
 stages=db.execute(f'''SELECT t.kind,t.status,coalesce(a.receipt->>'physical_host','coordinator'),count(*)
  FROM {SCHEMA}.rough_tasks t LEFT JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
  WHERE t.profile=%s GROUP BY 1,2,3 ORDER BY 1,2,3''',(p['profile'],)).fetchall()
 fresh=db.execute(f'''SELECT coalesce(a.receipt->>'physical_host','unknown'),t.kind,count(*)
  FROM {SCHEMA}.rough_tasks t JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
  JOIN household_video_index.partition_data n ON n.asset=t.asset
  JOIN household_video_index.provenance_data b ON b.asset=t.asset
  WHERE t.profile=%s AND t.status='complete' AND t.updated>%s AND t.kind IN ('general_chunk','general_video')
  AND n.source_version=t.payload->>'source_sha256' AND b.binding_digest=t.payload->>'binding_digest'
  AND EXISTS(SELECT 1 FROM {SCHEMA}.model_results r WHERE r.run='general-'||t.id AND r.model='linked_generic_v1')
  GROUP BY 1,2 ORDER BY 1,2''',(p['profile'],p['since'])).fetchall()
 duplicate=db.execute(f'''SELECT count(*) FROM (SELECT a.task FROM {SCHEMA}.rough_attempts a
  JOIN {SCHEMA}.rough_tasks t ON t.id=a.task WHERE t.profile=%s AND a.receipt->>'provider_started'='true'
  GROUP BY a.task HAVING count(*)>1) q''',(p['profile'],)).fetchone()[0]
 errors=db.execute(f'''SELECT t.kind,a.receipt->'last_error'->>'type',count(*) FROM {SCHEMA}.rough_tasks t
  JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease WHERE t.profile=%s AND t.status!='complete'
  AND a.receipt ? 'last_error' GROUP BY 1,2''',(p['profile'],)).fetchall()
services=[];recent=[]
for w in p['workers']:
 if w['host']=='Piglet':
  unit='video-backfill-piglet-'+str(w['slot'])
  services.append(subprocess.check_output(['systemctl','show',unit,'-p','Id,ActiveState,MainPID,NRestarts'],text=True))
  log=subprocess.check_output(['journalctl','-u',unit,'-n','12','--no-pager','-o','cat'],text=True)
  for line in log.splitlines():
   if line.startswith('{'):
    try:
     value=json.loads(line);recent.append({'unit':unit,**{k:value[k] for k in ('host','stage','status','error','reason') if k in value}})
    except ValueError:pass
   elif any(word in line for word in ('Error:','Exception:','Traceback')):recent.append({'unit':unit,'error':line[-240:]})
report=pathlib.Path('/var/lib/household-video/coordinator-v1/video-backfill-health/current.json')
print(json.dumps({'observed':time.time(),'stages':stages,'fresh_saved_since_handoff':fresh,
 'duplicate_provider_starts':duplicate,'errors':errors,'services':services,'recent_worker_events':recent,
 'dashboard':json.loads(report.read_bytes()) if report.exists() else None}))
"""

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--fleet',type=Path,required=True)
    parser.add_argument('--require-both-backends',action='store_true')
    args=parser.parse_args();root=args.fleet;plan=json.loads((root/'fleet.json').read_bytes())
    migration=json.loads((root/'migration/drain.json').read_bytes())
    result=remote('pumped-piglet',READ,{**plan,'since':migration['observed']})
    result['mac_services']=[]
    for w in plan['workers']:
        if w['host']!='Mac':continue
        label='com.panderosystems.video-backfill-mac-'+str(w['slot'])
        status=subprocess.run(['launchctl','print',f'gui/{os.getuid()}/'+label],capture_output=True,text=True)
        result['mac_services'].append({'label':label,'loaded':status.returncode==0,
            'status':[s.strip() for s in status.stdout.splitlines() if s.strip().startswith(('state =','pid =','last exit code ='))]})
    (root/'status.json').write_bytes(encoded(result));print(json.dumps(result,indent=2))
    if args.require_both_backends:
        hosts={r[0] for r in result['fresh_saved_since_handoff'] if r[2]>0}
        if not {'Mac','Piglet'}<=hosts or result['duplicate_provider_starts']:
            raise SystemExit('fresh unique output from both backends required')
