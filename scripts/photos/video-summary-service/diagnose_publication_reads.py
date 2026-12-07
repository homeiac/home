#!/usr/bin/env python3
"""Inspect bounded DB resource signals and sanitized publication query plans."""
import argparse,json,os,subprocess
from pathlib import Path
from provision_k8s import KUB,database

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cases',type=Path,required=True);a=p.parse_args()
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
print(database('database','postgres-postgresql-0','postgres','photo_enrichment',"""
 BEGIN READ ONLY; SET LOCAL statement_timeout='8s';
 SELECT json_build_object('role',usename,'application',application_name,'state',state,
 'wait',wait_event,'query_sha',md5(query),'seconds',extract(epoch from now()-query_start))
 FROM pg_stat_activity WHERE datname=current_database() AND state='active';
 SELECT json_build_object('view',c.oid::regclass::text,'definition',pg_get_viewdef(c.oid))
 FROM pg_class c WHERE c.oid IN ('household_video_index.frames'::regclass,
 'household_video_index.observations'::regclass,'household_video_current_actions'::regclass,
 'household_video_action_evaluation.current_rough_visibility'::regclass);
 SELECT json_build_object('table',tablename,'index',indexname,'definition',indexdef)
 FROM pg_indexes WHERE schemaname='household_video_action_evaluation'
 AND tablename IN ('enrichment_result_keys','enrichment_runs','rough_tasks','result_context','context_references','video_versions');
 SELECT json_build_object('index',c.relname,'valid',i.indisvalid,'ready',i.indisready,'live',i.indislive)
 FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid WHERE c.relname LIKE 'summary_%%';
 SELECT json_build_object('pid',pid,'role',usename,'backend',backend_type,'state',state,'wait',wait_event,
 'xact_seconds',extract(epoch from now()-xact_start),'query_seconds',extract(epoch from now()-query_start),
 'blockers',pg_blocking_pids(pid)) FROM pg_stat_activity WHERE datname=current_database() AND xact_start IS NOT NULL;
 SELECT row_to_json(p) FROM pg_stat_progress_create_index p;
 ROLLBACK;
"""),flush=True)
pod=json.loads(subprocess.check_output(KUB+['get','pod','postgres-postgresql-0','-n','database','-o','json']))
print(json.dumps({'database_node':pod['spec']['nodeName'],'resources':[c.get('resources') for c in pod['spec']['containers']],
                 'restarts':[c['restartCount'] for c in pod['status'].get('containerStatuses',[])]}),flush=True)
for command in [KUB+['top','pod','postgres-postgresql-0','-n','database'],KUB+['top','node',pod['spec']['nodeName']],KUB+['top','pod','-n','video-summary']]:
    subprocess.run(command,check=False)
code=r'''
import json
from video_summary_service.api import read_database
with read_database('8s') as db:
 rows=db.execute("SELECT state,wait_event_type,wait_event,count(*),max(extract(epoch from now()-query_start)) FROM pg_stat_activity WHERE datname=current_database() GROUP BY state,wait_event_type,wait_event").fetchall()
 print(json.dumps({'database_waits':rows},default=str))
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
asset=json.loads(a.cases.read_bytes())[0]['asset']
code='asset='+repr(asset)+'\n'+r'''
import json
from video_summary_service import api,reader
class Capture:
 def execute(self,sql,params):self.sql=sql;self.params=params;return self
 def fetchall(self):return []
c=Capture();reader.by_video(c,api.SCHEMA,asset)
def clean(node):
 return {k:node[k] for k in ('Node Type','Relation Name','Plan Rows','Total Cost') if k in node}|{'Plans':[clean(n) for n in node.get('Plans',[])]}
with api.read_database('8s') as db:
 settings=db.execute("SELECT name,setting FROM pg_settings WHERE name IN ('jit','jit_above_cost','enable_nestloop','work_mem')").fetchall()
 plan=db.execute('EXPLAIN (FORMAT JSON) '+c.sql,c.params).fetchone()[0][0]
 print(json.dumps({'settings':settings,'plan':clean(plan['Plan']),'jit':plan.get('JIT')},indent=2))
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
subprocess.run(KUB+['exec','-n','database','postgres-postgresql-0','--','sh','-c',
    'for f in /sys/fs/cgroup/cpu.stat /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory.events /sys/fs/cgroup/io.stat /proc/pressure/cpu /proc/pressure/memory /proc/pressure/io; do if test -r "$f"; then echo "$f"; cat "$f"; fi; done'],check=False)
