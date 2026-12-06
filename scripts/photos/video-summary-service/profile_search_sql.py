#!/usr/bin/env python3
"""Measure aggregate search stages without private rows or mutation."""
import os,subprocess
from pathlib import Path
from provision_k8s import KUB
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
module=(Path(__file__).parent/'search_projection_experiment.py').read_text()
code=module+'''\nimport json,time,psycopg
with psycopg.connect(service='photo_pipeline',connect_timeout=10,autocommit=True) as db:
 for name,query in [('sources',SQL[:SQL.index('), latest AS')]+') SELECT count(*) FROM sources'),('latest',SQL[:SQL.index('), snapshots AS')]+') SELECT count(*) FROM latest')]:
  start=time.monotonic()
  try:
   with db.transaction():
    db.execute('SET TRANSACTION READ ONLY');db.execute("SET LOCAL statement_timeout='20s'")
    db.execute('SET LOCAL enable_nestloop=off');db.execute('SET LOCAL jit=off')
    count=db.execute(query).fetchone()[0]
   print(json.dumps({'stage':name,'count':count,'seconds':round(time.monotonic()-start,3)}),flush=True)
  except psycopg.Error as e:print(json.dumps({'stage':name,'error':type(e).__name__}),flush=True)
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
