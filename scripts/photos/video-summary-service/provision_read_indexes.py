#!/usr/bin/env python3
"""Install PR-reviewed lookup indexes through the existing Kubernetes DB route."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from uuid import uuid4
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


class PsqlSession:
    """Keep the native session lock across inspection and concurrent DDL."""
    def __init__(self,command: list[str]) -> None:
        self.process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)

    def execute(self,sql: str) -> list[dict]:
        """Read JSON rows until this command's unique acknowledgement."""
        marker=str(uuid4())
        self.process.stdin.write(sql+'\nSELECT json_build_object(\'ack\',\''+marker+"');\n")
        self.process.stdin.flush()
        rows=[]
        for line in self.process.stdout:
            if not line.strip():continue
            row=json.loads(line)
            if row=={'ack':marker}:return rows
            rows.append(row)
        raise RuntimeError('native_index_session_failed')

    def close(self) -> None:
        """Closing the session also releases its PostgreSQL advisory lock."""
        try:self.process.stdin.close()
        except BrokenPipeError:pass
        self.process.wait(timeout=30)
        self.process.stdout.close()


def install_indexes(db: PsqlSession, statements: list[str], names: list[str], revision: str, repair: bool, schema: str = 'household_video_action_evaluation') -> None:
    """Serialize this operator and revalidate native identity before repair."""
    if schema not in ('household_video_action_evaluation','household_video_index','public','video_action_queries'):raise ValueError('unexpected_index_schema')
    if not db.execute('SELECT json_build_object(\'locked\',pg_try_advisory_lock(1359027910,510));')[0]['locked']:
        raise ValueError('index_operator_already_running')
    db.execute("SET lock_timeout='5min'; SET statement_timeout='15min';")
    for sql,name in zip(statements,names):
        check="SELECT json_build_object('oid',i.indexrelid,'valid',i.indisvalid AND i.indisready,'definition',pg_get_indexdef(i.indexrelid),'building',EXISTS(SELECT 1 FROM pg_stat_progress_create_index p WHERE p.index_relid=i.indexrelid)) FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='"+schema+"' AND c.relname='"+name+"';"
        rows=db.execute(check);info=rows[0] if rows else None
        if repair_required(sql,info,repair):
            rows=db.execute(check);current=rows[0] if rows else None
            if not current or current['oid']!=info['oid'] or not repair_required(sql,current,True):
                raise ValueError('index_changed_before_repair')
            db.execute('DROP INDEX CONCURRENTLY '+schema+'.'+name+';')
        db.execute(sql+';')
        info=db.execute(check)[0]
        valid=info['valid'] and matches_definition(sql,info['definition'])
        print(json.dumps({'index':name,'valid':valid,'merged_revision':revision}),flush=True)
        if not valid:raise ValueError('index_invalid_requires_repair:'+name)


def main() -> None:
    """Require merged source, build indexes online, and verify native validity."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pr',type=int,required=True)
    parser.add_argument('--repair-invalid',action='store_true',help='Rebuild only an idle invalid index matching the exact reviewed definition')
    parser.add_argument('--people-catalog',action='store_true',help='Install the reviewed native UUID frame lookup index')
    args=parser.parse_args()
    sql_path=HERE/'kubernetes/people-catalog-indexes.sql' if args.people_catalog else SQL
    schema='public' if args.people_catalog else 'household_video_action_evaluation'
    state=json.loads(subprocess.check_output(['gh','pr','view',str(args.pr),'--repo','homeiac/home',
        '--json','state,baseRefName,mergeCommit'],text=True))
    if state['state']!='MERGED' or state['baseRefName']!='master':raise ValueError('merged_master_pr_required')
    revision=state['mergeCommit']['oid']
    subprocess.run(['git','fetch','origin',revision],cwd=ROOT,check=True,capture_output=True)
    for path in (Path(__file__).resolve(),sql_path):
        saved=subprocess.check_output(['git','show',revision+':'+path.relative_to(ROOT).as_posix()],cwd=ROOT)
        if saved!=path.read_bytes():raise ValueError('operator_input_differs_from_merged_pr')
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    statements=[s.strip() for s in re.sub(r'--[^\n]*','',sql_path.read_text()).split(';') if s.strip()]
    names=[]
    for sql in statements:
        match=re.fullmatch(r'CREATE INDEX CONCURRENTLY IF NOT EXISTS (summary_[a-z_]+)\s+ON '+re.escape(schema)+r'\.([a-z_]+)\s+\([a-zA-Z_,\s]+\)',sql)
        if not match:raise ValueError('unexpected_index_statement')
        if args.people_catalog and match[2]!='household_video_native_face_frames':raise ValueError('unexpected_people_index_relation')
        names.append(match[1])
    command=KUB+['exec','-i','-n','database','postgres-postgresql-0','--','psql','-XqAt','-v','ON_ERROR_STOP=1','-U','postgres','-d','photo_enrichment']
    db=PsqlSession(command)
    try:install_indexes(db,statements,names,revision,args.repair_invalid,schema)
    finally:db.close()


if __name__=='__main__':main()
