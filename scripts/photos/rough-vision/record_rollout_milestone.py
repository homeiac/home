"""Seal current native progress and evidence links without claiming campaign completion."""
import argparse
import json
from pathlib import Path
import sys
import time
from rollout_contract import encoded
from rollout_io import seal,pin
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''
import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store as s
database,_=s.native()
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 by_owner=db.execute(f"SELECT owner,kind,status,count(*),min(updated),max(updated) FROM {s.SCHEMA}.rough_tasks WHERE profile=%s AND owner IS NOT NULL GROUP BY 1,2,3 ORDER BY 1,2,3",(p['profile'],)).fetchall()
 videos=db.execute(f"SELECT asset,scope,digest,host_root FROM {s.SCHEMA}.current_rough_campaign_outputs WHERE profile=%s AND scope LIKE 'video-%%' ORDER BY observed",(p['profile'],)).fetchall()
 errors=db.execute(f"SELECT kind,status,reason,count(*) FROM {s.SCHEMA}.rough_tasks WHERE profile=%s AND status IN ('failed','reconciliation_required','superseded') GROUP BY 1,2,3",(p['profile'],)).fetchall()
services={}
inventory=subprocess.check_output(['systemctl','list-units','--all','--type=service','--no-legend','--no-pager'],text=True)
names=[line.split()[0] for line in inventory.splitlines() if line.split() and any(k in line.split()[0] for k in ('household-mmaction','household-video','household-face','household-custody','household-mac','daft-ray'))]
for name in names:
 r=subprocess.run(['systemctl','show',name,'-p','Id','-p','ActiveState','-p','MainPID'],capture_output=True,text=True)
 services[name]={'exit':r.returncode,'state':r.stdout}
print(json.dumps({'observed':time.time(),'status':s.status(p['profile']),'by_owner':by_owner,'video_outputs':videos,'task_errors':errors,'services':services}))
'''

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',required=True,type=Path);a=p.parse_args()
 c=json.loads(a.config.read_bytes());result=remote('pumped-piglet',READ,c)
 base=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/rollout'
 reviewer=Path('/Users/kumagopa/code/home/.worktrees/action-comparison-recovery/recovery')
 names=['first-rough-rollout-clip-independent-live-pg.json','rollout-source-join-independent-live-pg.json','tempo-memory-commit-independent-review.json',
  'tempo-live-adoption/1796406149893440000/summary.json','daemon-join-review/f0e76cc0b194365b2bb03b2b09ceb23d8d671c87ee98fdb9aed4d9d9b02feabd/review.json']
 result['independent_evidence']=[{'path':str(reviewer/n),'sha256':pin(reviewer/n)} for n in names if (reviewer/n).exists()]
 result['config']={'path':str(a.config.resolve()),'sha256':pin(a.config)}
 result['dashboard']=json.loads((base/'latest-dashboard-summary.json').read_bytes())
 result['browser_verification']={'basis':'owner actual browser interaction, not independent screenshot review','dashboard_version':7,'exact_trace':'05d938ccc27768ab0a7696bdbea647e7','centered_graph_and_expanded_waterfall_observed':True,'exact_explore_link_observed':True}
 joins=sorted((base/'join-readbacks').glob('*/summary.json'))
 result['join_trace']=None if not joins else {'path':str(joins[-1]),'sha256':pin(joins[-1]),'readback':json.loads(joins[-1].read_bytes())}
 result['claims']={'campaign_complete':False,'calibrated':False,'accepted_actions':0,'login_free_reboot_qualified':False,'provider_internal_timings':'unknown','video_summary_admission_runtime_verified':bool(result['join_trace'] and result['join_trace']['readback']['summary_admission_observed'])}
 result['merged_prs']=[434,436,437,438]
 out=base/'milestones'/str(time.time_ns())/'outcome.json';seal(out,encoded(result))
 print(json.dumps({'path':str(out),'sha256':pin(out),'observed':result['observed'],'status':result['status'],'by_owner':result['by_owner'],'video_outputs':result['video_outputs'],'task_errors':result['task_errors']},indent=2))
