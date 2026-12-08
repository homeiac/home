#!/usr/bin/env python3
"""Explain coverage refreshes; optional bounded measurement returns no media rows."""
import argparse
import os
from pathlib import Path
import re
import subprocess
from provision_k8s import KUB


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('view',choices=['face_coverage','frame_coverage','retained_coverage'])
    parser.add_argument('--hash-joins',action='store_true')
    parser.add_argument('--analyze',action='store_true',help='Measure once with a 15-second deadline')
    parser.add_argument('--local-definition',action='store_true',help='Explain the checked-out definition without installing it')
    args=parser.parse_args()
    source_sql=None
    if args.local_definition:
        ddl=(Path(__file__).parent/'kubernetes/video-action-index.sql').read_text()
        source_sql=re.search(r'CREATE MATERIALIZED VIEW(?: IF NOT EXISTS)? video_action_queries\.'+args.view+r' AS\s+(.*?) WITH (?:NO )?DATA;',ddl,re.S)[1]
    code='source_sql='+repr(source_sql)+'\nview='+repr(args.view)+'\nhash_joins='+repr(args.hash_joins)+'\nanalyze='+repr(args.analyze)+'\n'+r'''
import json
from video_summary_service.api import read_database
with read_database('15s' if analyze else '5s') as db:
 db.execute("SET LOCAL jit=off; SET LOCAL work_mem='16MB'; SET LOCAL max_parallel_workers_per_gather=0")
 if hash_joins: db.execute('SET LOCAL enable_nestloop=off')
 sql=source_sql or db.execute("SELECT definition FROM pg_matviews WHERE schemaname='video_action_queries' AND matviewname=%s",(view,)).fetchone()[0]
 plan=db.execute(('EXPLAIN (ANALYZE, FORMAT JSON) ' if analyze else 'EXPLAIN (FORMAT JSON) ')+sql).fetchone()[0][0]['Plan']
 def show(node,depth=0):
  print(json.dumps(dict(depth=depth,node=node['Node Type'],rows=node['Plan Rows'],cost=node['Total Cost'],relation=node.get('Relation Name'),join=node.get('Join Filter'),index=node.get('Index Name'),actual_rows=node.get('Actual Rows'),actual_ms=node.get('Actual Total Time'))))
  for child in node.get('Plans',[]):show(child,depth+1)
 show(plan)
'''
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)


if __name__=='__main__':main()
