#!/usr/bin/env python3
"""Measure the unchanged catalog query with transaction-local planner settings."""
import os,subprocess
from pathlib import Path
from provision_k8s import KUB
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
code=r'''
import json,time,psycopg
from video_summary_service.reader import catalog
with psycopg.connect(service='photo_pipeline',autocommit=True) as db:
 with db.transaction():
  db.execute('SET TRANSACTION READ ONLY')
  db.execute("SET LOCAL statement_timeout='20s'")
  db.execute('SET LOCAL enable_nestloop=off')
  db.execute('SET LOCAL jit=off')
  start=time.monotonic()
  try:
   rows=catalog(db,'household_video_action_evaluation','all',None)
   print(json.dumps({'count':len(rows),'seconds':round(time.monotonic()-start,3)}))
  except Exception as e:print(json.dumps({'error_type':type(e).__name__,'seconds':round(time.monotonic()-start,3)}))
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
