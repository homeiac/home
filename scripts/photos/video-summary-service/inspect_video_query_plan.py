#!/usr/bin/env python3
"""Read-only SQL prototype/plan check through the deployed reader's identities."""
import argparse
import ast
import os
from pathlib import Path
import subprocess
from provision_k8s import KUB


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout',type=int,default=5,choices=range(1,16))
    parser.add_argument('--analyze',action='store_true')
    parser.add_argument('--plan',action='store_true')
    parser.add_argument('--sample',type=int)
    parser.add_argument('--stage',choices=['committed','faces','actions'])
    args=parser.parse_args()
    path=Path(__file__).parent/'video_summary_service/video_actions.py'
    sql=next(ast.literal_eval(n.value) for n in ast.parse(path.read_text()).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SQL' for t in n.targets))
    if args.sample:
        sql=sql.replace('), committed AS', ' LIMIT '+str(max(1,min(args.sample,5000)))+'), committed AS')
    if args.stage:
        following={'committed':'publication_keys','faces':'raw_actions','actions':'people_coverage'}[args.stage]
        sql=sql[:sql.index('), '+following+' AS')]+') SELECT count(*) FROM '+args.stage
    names_sql=next(ast.literal_eval(n.value) for n in ast.parse(path.read_text()).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='NAMES_SQL' for t in n.targets))
    code='names_sql='+repr(names_sql)+'\ntimeout='+repr(str(args.timeout)+'s')+'\nsql='+repr(sql)+'\nanalyze='+repr(args.analyze)+'\nplan='+repr(args.plan)+'\n'+r'''
import json,time
from video_summary_service.people_catalog import immich_reader
from video_summary_service.api import read_database
from video_summary_service.publications import COMPOSER_VERSION
with immich_reader() as db:
 names=[dict(person_id=p,name=n) for p,n in db.execute(names_sql).fetchall()]
with read_database(timeout) as db:
 db.execute("SET LOCAL jit=off; SET LOCAL enable_nestloop=off; SET LOCAL work_mem='16MB'; SET LOCAL max_parallel_workers_per_gather=0")
 params=dict(composer=COMPOSER_VERSION,names=json.dumps(names,sort_keys=True,separators=(',',':')),after=None,limit=4,view='matches',coverage='any',gap='all',face_backfill='any')
 started=time.monotonic()
 if analyze or plan:
  result=db.execute(('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' if analyze else 'EXPLAIN (FORMAT JSON) ')+sql,params).fetchone()[0]
 else:
  result=db.execute(sql,params).fetchone()[0]
  if isinstance(result,dict): result['results']=[{k:v for k,v in r.items() if k not in ('actions','people')} for r in result['results']]
 print(json.dumps(dict(seconds=time.monotonic()-started,result=result)))
'''
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)


if __name__=='__main__':
    main()
