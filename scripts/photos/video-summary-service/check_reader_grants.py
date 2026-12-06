#!/usr/bin/env python3
"""Verify reader roles have no data mutation, ownership or role-admin capabilities."""
import os
import subprocess
from pathlib import Path
from provision_k8s import KUB
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
for ns,target,user,name in [('database','postgres-postgresql-0','postgres','photo_enrichment'),('immich-pilot','deploy/immich-postgres','immich','immich')]:
    sql="""BEGIN READ ONLY;
    SELECT count(*) FROM pg_roles WHERE rolname='video_summary_reader'
      AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls);
    SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE c.relkind IN ('r','p','v','m') AND n.nspname NOT IN ('pg_catalog','information_schema')
      AND (has_table_privilege('video_summary_reader',c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER')
           OR c.relowner=(SELECT oid FROM pg_roles WHERE rolname='video_summary_reader'));
    SELECT count(*) FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname='video_summary_reader');
    ROLLBACK;"""
    result=subprocess.run(KUB+['exec','-i','-n',ns,target,'--','psql','-XqAt','-v','ON_ERROR_STOP=1','-U',user,'-d',name],input=sql,text=True,capture_output=True,timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.strip())
    counts=result.stdout.strip().splitlines()
    if counts!=['0','0','0']:raise ValueError('reader_grants_not_least_privilege:'+name)
    print(name+': reader has no mutation grants, ownership, privileged roles or memberships')
