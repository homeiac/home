#!/usr/bin/env python3
"""Probe native predicates and the source-current projection without private output."""
import json,os,subprocess
from pathlib import Path
from provision_k8s import KUB
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
module=(Path(__file__).parent/'search_projection_experiment.py').read_text()
code=module+'''\nimport json,psycopg
from psycopg.types.json import Jsonb
with psycopg.connect(service='photo_pipeline',connect_timeout=10) as db:
 db.execute('SET TRANSACTION READ ONLY')
 db.execute("SET LOCAL statement_timeout='20s'")
 positive={'filename':'holiday.MOV','pose_observations':10}
 negative={'filename':'ordinary.mp4','pose_observations':1}
 predicate='$ ? (@.filename like_regex "holiday" flag "i" && @.pose_observations >= $minimum)'
 checks=[db.execute('SELECT jsonb_path_exists(%s,%s::jsonpath,%s)',(Jsonb(doc),predicate,Jsonb({'minimum':2}))).fetchone()[0] for doc in (positive,negative,{})]
 assert checks==[True,False,False]
 db.execute('SET LOCAL enable_nestloop=off')
 db.execute('SET LOCAL jit=off')
 sql,_=sql_for('$ ? (exists(@.asset))')
 rows=db.execute(sql,('$ ? (exists(@.asset))',Jsonb({}),2,0)).fetchall()
 print(json.dumps({'native_predicate_counterexamples':checks,'source_current_projection_rows':len(rows),'projection_fields':sorted(rows[0][0]) if rows else []}))
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
