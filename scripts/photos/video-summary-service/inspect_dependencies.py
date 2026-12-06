#!/usr/bin/env python3
"""Inspect service-specific routing, database grants and receipt volume metadata."""
import json, os, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import remote
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
for ns in ('database','immich-pilot','claudecodeui'):
 r=json.loads(subprocess.check_output(['kubectl','--request-timeout=15s','get','svc,pods','-n',ns,'-o','json']))
 print(json.dumps({'namespace':ns,'items':[{'kind':x['kind'],'name':x['metadata']['name'],'labels':x['metadata'].get('labels'), 'ports':x['spec'].get('ports'), 'node':x['spec'].get('nodeName')} for x in r['items'] if any(s in x['metadata']['name'] for s in ('postgres','video-codex'))]}))
print(json.dumps(remote('pumped-piglet',r'''
import json,os,sys
sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
import psycopg
os.environ['PGSERVICEFILE']='/etc/photo-enrichment/pg_service.conf';os.environ['PGPASSFILE']='/etc/photo-enrichment/pgpass'
with psycopg.connect(service='photo_pipeline',connect_timeout=10) as db:
 db.execute('SET TRANSACTION READ ONLY')
 role=db.execute('SELECT current_user,rolsuper,rolcreaterole FROM pg_roles WHERE rolname=current_user').fetchone()
 tables=db.execute("SELECT schemaname,tablename FROM pg_tables WHERE schemaname IN ('household_video_index','household_video_action_evaluation') OR tablename LIKE 'household_video%' OR tablename='photo_place_cache'").fetchall()
 print(json.dumps({'role':role,'tables':tables}))
''',{})))
