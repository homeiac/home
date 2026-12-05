"""Drain the old finite launcher and admit its remaining manifest to the PG queue.

Only the named backfill launcher is paused. Its already-started refresh children
finish normally. No provider process is interrupted or automatically resubmitted.
Run --snapshot first; --apply retains the drain and admission receipts privately.
"""
import argparse
import inspect
import json
from pathlib import Path
import subprocess
import shlex

from enrichment_client import ssh
from enrichment_repository import encoded
from monitor_video_backfill import receipt_snapshot
from rollout_io import seal


DRAIN=r'''
import json,os,pathlib,signal,sys,time
p=json.load(sys.stdin);root=pathlib.Path(p['output']);proc=pathlib.Path('/proc')/str(p['pid'])
def alive():
 return proc.exists() and proc.joinpath('stat').read_text().split(') ')[1][0]!='Z'
def refresh_children():
 children=[]
 for d in pathlib.Path('/proc').glob('[0-9]*'):
  try:
   stat=d.joinpath('stat').read_text().split(') ')[1].split()
   argv=d.joinpath('cmdline').read_bytes().decode().split('\0')
   if int(stat[1])==p['pid'] and stat[0]!='Z' and any(a.endswith('/general_scale_worker.py') for a in argv):children.append(int(d.name))
  except (OSError,ValueError):pass
 return children
stopped=False
if p['apply'] and alive():
 argv=proc.joinpath('cmdline').read_bytes().decode().split('\0')
 if not any(a.endswith('/general_scale_worker.py') for a in argv):raise ValueError('launcher_identity')
 plan=json.loads(pathlib.Path(argv[-2]).read_bytes())
 if plan['profile']!=p['profile'] or plan['output']!=p['output']:raise ValueError('launcher_scope')
 os.kill(p['pid'],signal.SIGSTOP)
 try:
  deadline=time.monotonic()+1200
  while refresh_children():
   if time.monotonic()>deadline:raise TimeoutError('refresh_children_still_running')
   time.sleep(2)
  os.kill(p['pid'],signal.SIGTERM);os.kill(p['pid'],signal.SIGCONT)
  stopped=True
 except BaseException:
  if alive():os.kill(p['pid'],signal.SIGCONT)
  raise
snapshot=receipt_snapshot(root,p['manifest'])
print(json.dumps({'profile':p['profile'],'stopped':stopped,'remaining_refresh_children':refresh_children(),
 'receipts':snapshot,'observed':time.time()}))
'''

SEED=r"""
import json,sys,time
p=json.load(sys.stdin);sys.path.insert(0,p['release']['root'])
from enrichment_server import connect
from enrichment_repository import SCHEMA,digest
from general_scale_queue import GeneralQueue
config=json.loads(open(p['release']['root']+'/general-config.json').read())
if config['profile']!=p['profile']:raise ValueError('profile_mismatch')
sys.path.append(str(__import__('pathlib').Path(config['native_store']).parent))
import rollout_store as native
_,snapshot=native.native();jobs,_=snapshot();versions={j['asset']:j['source_version'] for j in jobs}
counts={}
with connect() as db:
 q=GeneralQueue(db,p['profile'])
 for row in p['manifest']['description_candidates']:
  if not row['whole_video_saved'] or not row['scopes_without_gps_adapter']:continue
  asset=row['asset'];state=p['receipts']['descriptions'][asset]
  if state in ('complete','skipped_no_saved_location','needs_review'):
   counts[state]=counts.get(state,0)+1
   if state=='needs_review':
    db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='reconciliation_required',reason='legacy_backfill_held',updated=%s WHERE profile=%s AND asset=%s AND status='pending'",(time.time(),p['profile'],asset))
   continue
  with db.transaction():
   existing=db.execute(f'SELECT kind,status FROM {SCHEMA}.rough_tasks WHERE profile=%s AND asset=%s',(p['profile'],asset)).fetchall()
   if any(k!='general_backfill' for k,s in existing):
    counts['retained_existing_tasks']=counts.get('retained_existing_tasks',0)+1
    continue
   current=db.execute('SELECT n.source_version,b.binding_digest FROM household_video_index.partition_data n JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s',(asset,)).fetchone()
   if current!=(row['source_sha256'],row['binding_digest']):raise ValueError('manifest_source_changed')
   base={'asset':asset,'source_version':versions[asset],'source_sha256':row['source_sha256'],'binding_digest':row['binding_digest']}
   db.execute(f'''INSERT INTO {SCHEMA}.rough_campaign_sources VALUES(%s,%s,%s,%s,%s,'pending','gps_backfill_preflight',%s)
    ON CONFLICT(profile,asset) DO NOTHING''',(p['profile'],asset,base['source_version'],*current,time.time()))
   payload={**base,'scope_id':'gps-backfill','input_digest':digest(base)}
   q.task(asset,'general_backfill','gps-backfill',payload)
   counts['queued_preflights']=counts.get('queued_preflights',0)+1
print(json.dumps({'profile':p['profile'],'counts':counts}))
"""


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deployment',type=Path,required=True)
    parser.add_argument('--release',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args();root=args.deployment
    plan=json.loads((root/'worker-plan.json').read_bytes())
    launch=json.loads((root/'active-launch.json' if (root/'active-launch.json').exists() else root/'execution/detached.json').read_bytes())
    prefix=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig')]
    pods=json.loads(subprocess.check_output(prefix+['get','pods','-n','claudecodeui','-l','app=video-codex-agent','-o','json']))['items']
    pod=next(x['metadata']['name'] for x in pods if x['status']['phase']=='Running' and x['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu')
    code='from pathlib import Path\nfrom collections import Counter\n'+inspect.getsource(receipt_snapshot)+DRAIN
    packet={'profile':plan['profile'],'pid':launch['pid'],'output':plan['output'],'manifest':plan['backfill_manifest'],'apply':args.apply}
    if args.apply and (args.output/'drain.json').exists():
        result=json.loads((args.output/'drain.json').read_bytes())
        if result['profile']!=plan['profile'] or result['remaining_refresh_children']:
            raise ValueError('completed_matching_drain_required')
    else:
        result=json.loads(subprocess.check_output(prefix+['exec','-i','-n','claudecodeui',pod,'-c','implementer','--','python3','-c',code],input=json.dumps(packet).encode(),timeout=1250))
        seal(args.output/'drain.json',encoded(result))
    if args.apply:
        packet={'profile':plan['profile'],'manifest':plan['backfill_manifest'],
            'receipts':result['receipts'],'release':json.loads(args.release.read_bytes())}
        run=subprocess.run(ssh('pumped-piglet')+[shlex.join(['/usr/bin/python3','-c',SEED])],
                           input=json.dumps(packet),capture_output=True,text=True,timeout=180)
        if run.returncode:
            seal(args.output/'seed-error.json',encoded({'exit':run.returncode,'stderr':run.stderr}))
            raise RuntimeError('seed_failed_see_private_receipt')
        seeded=json.loads(run.stdout)
        seal(args.output/'seed.json',encoded(seeded))
        print(json.dumps(seeded))
    else:
        from collections import Counter
        print(json.dumps({'states':dict(Counter(result['receipts']['descriptions'].values())),
                          'running_refresh_children':len(result['remaining_refresh_children'])}))


if __name__=='__main__':main()
