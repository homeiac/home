#!/usr/bin/env python3
"""Install only the merged, fixed native covering indexes for action queries."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from provision_k8s import HERE,KUB
from provision_read_indexes import PsqlSession,install_indexes


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pr',type=int,required=True)
    parser.add_argument('--repair-invalid',action='store_true',help='Repair only an idle invalid build with the exact reviewed definition')
    args=parser.parse_args()
    root=HERE.parents[2]
    path=HERE/'kubernetes/photo-action-read-indexes.sql'
    state=json.loads(subprocess.check_output(['gh','pr','view',str(args.pr),'--repo','homeiac/home','--json','state,baseRefName,mergeCommit'],text=True))
    if state['state']!='MERGED' or state['baseRefName']!='master':raise ValueError('merged_master_pr_required')
    revision=state['mergeCommit']['oid']
    subprocess.run(['git','fetch','origin',revision],cwd=root,check=True,capture_output=True)
    for file in (Path(__file__).resolve(),path,HERE/'provision_read_indexes.py'):
        if subprocess.check_output(['git','show',revision+':'+file.relative_to(root).as_posix()],cwd=root)!=file.read_bytes():
            raise ValueError('operator_differs_from_merged_pr')
    statements=[s.strip() for s in re.sub(r'--[^\n]*','',path.read_text()).split(';') if s.strip()]
    names=['summary_photo_face_coverage','summary_photo_source_size','summary_photo_source_scope']
    if len(statements)!=len(names) or any(not s.startswith('CREATE INDEX CONCURRENTLY IF NOT EXISTS '+n+'\n') for s,n in zip(statements,names)):
        raise ValueError('unexpected_index_definition')
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    db=PsqlSession(KUB+['exec','-i','-n','immich-pilot','deploy/immich-postgres','--','psql','-XqAt','-v','ON_ERROR_STOP=1','-U','immich','-d','immich'])
    try:install_indexes(db,statements,names,revision,args.repair_invalid,'public')
    finally:db.close()


if __name__=='__main__':main()
