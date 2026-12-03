"""Read PG migration/index counts through existing pod-local authentication."""
import json
import os
from pathlib import Path
import subprocess

SQL="""SELECT json_build_object('copy',(SELECT coalesce(json_agg(json_build_object('command',command,'type',type,'bytes',bytes_processed,'tuples',tuples_processed)),'[]') FROM pg_stat_progress_copy),'sessions',(SELECT coalesce(json_agg(json_build_object('state',state,'wait_type',wait_event_type,'wait',wait_event,'seconds',extract(epoch FROM now()-query_start))),'[]') FROM pg_stat_activity WHERE datname='photo_enrichment' AND pid<>pg_backend_pid() AND state='active'),'schema_exists',to_regnamespace('household_video_index') IS NOT NULL);"""
args=['kubectl','--kubeconfig',os.getenv('KUBECONFIG',str(Path.home()/'kubeconfig')),'-n','database','exec','-i','postgres-postgresql-0','--','psql','-XqAt','-U','postgres','-d','photo_enrichment','-v','ON_ERROR_STOP=1']
r=subprocess.run(args,input=SQL,text=True,capture_output=True,timeout=20);r.check_returncode();print(r.stdout.strip())
