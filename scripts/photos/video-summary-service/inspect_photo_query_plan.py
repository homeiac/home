#!/usr/bin/env python3
"""Inspect the deployed saved-photo SQL plan without returning private result rows."""
import argparse
import os
from pathlib import Path
import subprocess
from provision_k8s import KUB


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--analyze',action='store_true')
    parser.add_argument('--work-mem',default='64MB',choices=['16MB','64MB','128MB'])
    parser.add_argument('--local-sql',action='store_true')
    args=parser.parse_args()
    import ast
    sql=next(ast.literal_eval(n.value) for n in ast.parse((Path(__file__).parent/'video_summary_service/photo_actions.py').read_text()).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SQL' for t in n.targets)) if args.local_sql else None
    code='analyze='+repr(args.analyze)+'\nlocal_sql='+repr(sql)+'\nwork_mem='+repr(args.work_mem)+'\n'+'''
import json,time
from video_summary_service import photo_actions as p
from video_summary_service.people_catalog import immich_reader
def nodes(n):
 keys=('Node Type','Relation Name','Join Type','Plan Rows','Actual Rows','Actual Total Time','Actual Loops','Rows Removed by Join Filter','Temp Read Blocks','Temp Written Blocks','Sort Method','Sort Space Used','Hash Batches')
 return [{k:n[k] for k in keys if k in n}]+[r for c in n.get('Plans',[]) for r in nodes(c)]
with immich_reader() as db,db.transaction():
 db.execute('SET TRANSACTION READ ONLY')
 db.execute("SET LOCAL statement_timeout='60s'; SET LOCAL jit=off; SET LOCAL enable_nestloop=off")
 db.execute("SET LOCAL work_mem='"+work_mem+"'")
 generation,manifest=p.snapshot(db)
 params=dict(generation=generation,owner=manifest['owner'],library=manifest['library'],view='matches',coverage='any',gap='all',after=None,limit=4)
 prefix='EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ' if analyze else 'EXPLAIN (FORMAT JSON) '
 started=time.monotonic();result=db.execute(prefix+(local_sql or p.SQL),params).fetchone()[0][0]
 print(json.dumps(dict(seconds=time.monotonic()-started,plan=nodes(result['Plan']),execution_ms=result.get('Execution Time'))))
'''
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)


if __name__=='__main__':
    main()
