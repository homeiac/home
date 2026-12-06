#!/usr/bin/env python3
"""Inspect reader rollout, receipt freshness and deny-by-default egress safely."""
import json,os,subprocess
from pathlib import Path
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
kub=['kubectl','--request-timeout=20s']
if os.environ.get('K3S_API'):kub+=['--server='+os.environ['K3S_API']]
subprocess.run(kub+['get','deployment,pods,svc,vpa','-n','video-summary'],check=True)
code=r'''
import json,os,socket,psycopg
out={}
for service in ('photo_pipeline','immich_reader'):
 with psycopg.connect(service=service,connect_timeout=10,autocommit=True) as db:
  out[service]={'read_only':db.execute('SHOW default_transaction_read_only').fetchone()[0]}
  if service=='photo_pipeline':
   out['preparations']=db.execute("SELECT count(*),count(*) FILTER (WHERE checked_at>now()-interval '15 minutes'),sum(octet_length(raw)) FROM video_summary_receipts.preparations").fetchone()
   out['photo_campaigns']=db.execute("SELECT count(*),max(extract(epoch FROM now()-checked_at)),sum(jsonb_array_length(payload->'frame_photos')) FROM video_summary_receipts.photos").fetchone()
out['kubernetes_token_mounted']=os.path.exists('/var/run/secrets/kubernetes.io/serviceaccount/token')
try:
 with socket.create_connection(('ollama.ollama.svc.cluster.local',11434),timeout=3):out['model_port_blocked']=False
except (OSError,TimeoutError):out['model_port_blocked']=True
print(json.dumps(out,default=str))
'''
subprocess.run(kub+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
