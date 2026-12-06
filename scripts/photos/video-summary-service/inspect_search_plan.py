#!/usr/bin/env python3
"""Inspect aggregate query-planner estimates without running or printing media rows."""
import os,subprocess
from pathlib import Path
from provision_k8s import KUB
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
module=(Path(__file__).parent/'search_projection_experiment.py').read_text()
code=module+'''\nimport json,psycopg
from psycopg.types.json import Jsonb
with psycopg.connect(service='photo_pipeline',connect_timeout=10) as db:
 db.execute('SET TRANSACTION READ ONLY')
 plan=db.execute('EXPLAIN (FORMAT JSON) '+SQL,('$ ? (exists(@.asset))',Jsonb({}),2,0)).fetchone()[0][0]['Plan']
 def nodes(p):
  result=[{k:p[k] for k in ('Node Type','Relation Name','Plan Rows','Total Cost') if k in p}]
  for child in p.get('Plans',[]):result+=nodes(child)
  return result
 print(json.dumps(nodes(plan)))
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
