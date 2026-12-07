#!/usr/bin/env python3
"""Provision only the PR-reviewed publication schema and isolated writer identity."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
from provision_k8s import HERE,KUB,database,run

ROOT=HERE.parents[2]
SQL=HERE/'kubernetes/publications.sql'


def require_merged(pr: int) -> str:
    """Never migrate from unreviewed local schema or operator code."""
    state=json.loads(subprocess.check_output(['gh','pr','view',str(pr),'--repo','homeiac/home',
        '--json','state,baseRefName,mergeCommit'],text=True))
    if state['state']!='MERGED' or state['baseRefName']!='master':raise ValueError('merged_master_pr_required')
    revision=state['mergeCommit']['oid']
    subprocess.run(['git','fetch','origin',revision],cwd=ROOT,check=True,capture_output=True)
    for path in (Path(__file__).resolve(),SQL):
        saved=subprocess.check_output(['git','show',revision+':'+path.relative_to(ROOT).as_posix()],cwd=ROOT)
        if saved!=path.read_bytes():raise ValueError('operator_input_differs_from_merged_pr')
    return revision


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--pr',type=int,required=True)
    args=parser.parse_args();revision=require_merged(args.pr)
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    name='video-summary-publication-access'
    current=run(KUB+['get','secret',name,'-n','video-summary','--ignore-not-found','-o','json'])
    if current:
        passfile=base64.b64decode(json.loads(current)['data']['pgpass']).decode()
        password=passfile.strip().rsplit(':',1)[1]
    else:
        password=secrets.token_hex(32)
        service='[summary_publisher]\nhost=postgres-postgresql.database.svc.cluster.local\nport=5432\ndbname=photo_enrichment\nuser=video_summary_composer\nsslmode=prefer\n'
        passfile='postgres-postgresql.database.svc.cluster.local:5432:photo_enrichment:video_summary_composer:'+password+'\n'
        secret={'apiVersion':'v1','kind':'Secret','metadata':{'name':name,'namespace':'video-summary'},
            'type':'Opaque','stringData':{'pg_service.conf':service,'pgpass':passfile}}
        # Generated runtime identity stays in Kubernetes; no local credential copy.
        run(KUB+['create','-f','-'],json.dumps(secret))
    if not re.fullmatch('[0-9a-f]{64}',password):raise ValueError('unexpected_publisher_secret_format')
    sql="BEGIN;\n"+SQL.read_text()+"\nALTER ROLE video_summary_composer PASSWORD '"+password+"';\nCOMMIT;"
    database('database','postgres-postgresql-0','postgres','photo_enrichment',sql)
    checks=database('database','postgres-postgresql-0','postgres','photo_enrichment',"""
      SELECT json_build_object(
        'reader_select',has_table_privilege('video_summary_reader','video_summary_publications.revisions','SELECT'),
        'reader_insert',has_table_privilege('video_summary_reader','video_summary_publications.revisions','INSERT'),
        'publisher_insert',has_table_privilege('video_summary_composer','video_summary_publications.revisions','INSERT'),
        'publisher_update',has_table_privilege('video_summary_composer','video_summary_publications.revisions','UPDATE'),
        'publisher_delete',has_table_privilege('video_summary_composer','video_summary_publications.revisions','DELETE'));
    """)
    grants=json.loads(checks)
    if grants!={'reader_select':True,'reader_insert':False,'publisher_insert':True,'publisher_update':False,'publisher_delete':False}:
        raise ValueError('publication_role_boundary_failed')
    print(json.dumps({'merged_revision':revision,'grants':grants,'existing_reader_credentials_changed':False}))


if __name__=='__main__':main()
