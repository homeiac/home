#!/usr/bin/env python3
"""Install the reviewed saved-video query projection and online lookup indexes."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from provision_k8s import HERE,KUB,database
from provision_read_indexes import PsqlSession,install_indexes


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pr',type=int,required=True)
    args=parser.parse_args()
    root=HERE.parents[2]
    ddl=HERE/'kubernetes/video-action-index.sql'
    indexes=HERE/'kubernetes/video-action-read-indexes.sql'
    state=json.loads(subprocess.check_output(['gh','pr','view',str(args.pr),'--repo','homeiac/home','--json','state,baseRefName,mergeCommit'],text=True))
    if state['state']!='MERGED' or state['baseRefName']!='master':raise ValueError('merged_master_pr_required')
    revision=state['mergeCommit']['oid']
    subprocess.run(['git','fetch','origin',revision],cwd=root,check=True,capture_output=True)
    for path in (Path(__file__).resolve(),ddl,indexes,HERE/'provision_read_indexes.py',HERE/'video_summary_service/action_index.py'):
        if subprocess.check_output(['git','show',revision+':'+path.relative_to(root).as_posix()],cwd=root)!=path.read_bytes():
            raise ValueError('operator_differs_from_merged_pr')
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    database('database','postgres-postgresql-0','postgres','photo_enrichment','BEGIN;\n'+ddl.read_text()+'\nCOMMIT;')
    statements=[s.strip() for s in re.sub(r'--[^\n]*','',indexes.read_text()).split(';') if s.strip()]
    names=['summary_action_frame_receipt','summary_action_face_receipt','summary_action_retained_frame','summary_action_projected_frame_receipt','summary_action_projected_face_receipt']
    if len(statements)!=5 or any(not s.startswith('CREATE INDEX CONCURRENTLY IF NOT EXISTS '+n+'\n') for s,n in zip(statements,names)):
        raise ValueError('unexpected_index_definition')
    db=PsqlSession(KUB+['exec','-i','-n','database','postgres-postgresql-0','--','psql','-XqAt','-v','ON_ERROR_STOP=1','-U','postgres','-d','photo_enrichment'])
    try:
        install_indexes(db,statements[:2],names[:2],revision,False,'public')
        install_indexes(db,statements[2:3],names[2:3],revision,False,'household_video_index')
        install_indexes(db,statements[3:],names[3:],revision,False,'video_action_queries')
        # Initial bulk projection has no all-visible pages until vacuum runs.
        # Covering indexes otherwise still fetch every wide heap row.
        for table in ('frame_facts','face_facts','publication_actions'):
            db.execute('VACUUM (ANALYZE) video_action_queries.'+table+';')
            print(json.dumps(dict(derived_table=table,maintenance='vacuum_analyze',merged_revision=revision)),flush=True)
    finally:db.close()


if __name__=='__main__':main()
