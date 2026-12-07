#!/usr/bin/env python3
"""Install PR-reviewed lookup indexes through the existing Kubernetes DB route."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from provision_k8s import HERE,KUB

ROOT=HERE.parents[2]
SQL=HERE/'kubernetes/publication-read-indexes.sql'


def matches_definition(statement: str, definition: str) -> bool:
    """Reject a valid same-name index on different columns, order, or relation."""
    expected=statement.replace(' CONCURRENTLY IF NOT EXISTS','')
    expected=re.sub(r'\s+\(', ' USING btree (',expected,count=1)
    normalize=lambda value:re.sub(r'\s+','',value).lower()
    return normalize(expected)==normalize(definition)


def repair_required(statement: str, info: dict | None, requested: bool) -> bool:
    """Permit explicit repair only for this definition's idle invalid build."""
    if not info:return False
    if not matches_definition(statement,info['definition']):raise ValueError('index_definition_conflict')
    if info['valid']:return False
    if not requested or info['building']:raise ValueError('index_invalid_or_building')
    return True


def main() -> None:
    """Require merged source, build indexes online, and verify native validity."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pr',type=int,required=True)
    parser.add_argument('--repair-invalid',action='store_true',help='Rebuild only an idle invalid index matching the exact reviewed definition')
    args=parser.parse_args()
    state=json.loads(subprocess.check_output(['gh','pr','view',str(args.pr),'--repo','homeiac/home',
        '--json','state,baseRefName,mergeCommit'],text=True))
    if state['state']!='MERGED' or state['baseRefName']!='master':raise ValueError('merged_master_pr_required')
    revision=state['mergeCommit']['oid']
    subprocess.run(['git','fetch','origin',revision],cwd=ROOT,check=True,capture_output=True)
    for path in (Path(__file__).resolve(),SQL):
        saved=subprocess.check_output(['git','show',revision+':'+path.relative_to(ROOT).as_posix()],cwd=ROOT)
        if saved!=path.read_bytes():raise ValueError('operator_input_differs_from_merged_pr')
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    statements=[s.strip() for s in re.sub(r'--[^\n]*','',SQL.read_text()).split(';') if s.strip()]
    names=[]
    for sql in statements:
        match=re.fullmatch(r'CREATE INDEX CONCURRENTLY IF NOT EXISTS (summary_[a-z_]+)\s+ON household_video_action_evaluation\.([a-z_]+)\s+\([a-zA-Z_,\s]+\)',sql)
        if not match:raise ValueError('unexpected_index_statement')
        names.append(match[1])
    command=KUB+['exec','-i','-n','database','postgres-postgresql-0','--','psql','-XqAt','-v','ON_ERROR_STOP=1','-U','postgres','-d','photo_enrichment']
    for sql,name in zip(statements,names):
        check="SELECT json_build_object('valid',i.indisvalid AND i.indisready,'definition',pg_get_indexdef(i.indexrelid),'building',EXISTS(SELECT 1 FROM pg_stat_progress_create_index p WHERE p.index_relid=i.indexrelid)) FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='household_video_action_evaluation' AND c.relname='"+name+"';"
        prior=subprocess.check_output(command,input=check,text=True).strip()
        info=json.loads(prior) if prior else None
        if repair_required(sql,info,args.repair_invalid):
            subprocess.run(command,input="SET lock_timeout='5min'; SET statement_timeout='15min';\nDROP INDEX CONCURRENTLY household_video_action_evaluation."+name+';\n',text=True,check=True)
        # Concurrent builds wait for pre-existing snapshots. Observed source
        # transactions exceeded two minutes, so a five-second wait was too short. This
        # wait does not block normal source DML or cancel any peer transaction.
        subprocess.run(command,input="SET lock_timeout='5min'; SET statement_timeout='15min';\n"+sql+';\n',text=True,check=True)
        info=json.loads(subprocess.check_output(command,input=check,text=True))
        valid=info['valid'] and matches_definition(sql,info['definition'])
        print(json.dumps({'index':name,'valid':valid,'merged_revision':revision}),flush=True)
        if not valid:raise ValueError('index_invalid_requires_repair:'+name)


if __name__=='__main__':main()
