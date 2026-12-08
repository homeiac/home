"""Admit and run source-scoped identity catch-up on the existing Daft backfill queue."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

from enrichment_client import ssh
from enrichment_repository import digest, encoded
from rollout_io import seal

SERVER = r"""
import json,sys,time
p=json.load(sys.stdin)
sys.path.insert(0,p['release']['root'])
from enrichment_server import connect
from enrichment_repository import SCHEMA,digest
from general_scale_queue import GeneralQueue

profile=p['profile']
with connect() as db:
    q=GeneralQueue(db,profile)
    seeded=0
    for source in p['sources']:
        asset=source['asset']
        with db.transaction():
            db.execute("SET LOCAL lock_timeout='3s'")
            bindings=db.execute('''SELECT n.source_version,b.binding_digest
                FROM household_video_index.partition_data n
                JOIN household_video_index.provenance_data b USING(asset)
                WHERE n.asset=%s''',(asset,)).fetchone()
            if bindings!=(source['source_sha256'],source['binding_digest']):
                continue
            db.execute(f'''INSERT INTO {SCHEMA}.rough_campaign_sources
                VALUES(%s,%s,%s,%s,%s,'pending','identity_catch_up',%s)
                ON CONFLICT(profile,asset) DO NOTHING''',
                (profile,asset,source['source_version'],*bindings,time.time()))
            payload={**source,'scope_id':'identity-backfill','input_digest':digest(source)}
            q.task(asset,'general_backfill','identity-backfill',payload)
            seeded+=1
    rows=db.execute(f'''SELECT t.status,
                 a.receipt->'backfill'->>'status',
                 count(*),
                 sum(coalesce((a.receipt->'backfill'->'publication'->>'scopes')::int,0)),
                 sum(coalesce((a.receipt->'backfill'->'publication'->>'new_model_calls')::int,0)),
                 count(*) FILTER (WHERE a.receipt->>'provider_started'='true')
          FROM {SCHEMA}.rough_tasks t LEFT JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
          WHERE t.profile=%s GROUP BY 1,2 ORDER BY 1,2''',(profile,)).fetchall()
    errors=db.execute(f'''SELECT coalesce(a.receipt->'last_error'->>'type',t.reason),count(*)
          FROM {SCHEMA}.rough_tasks t LEFT JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
          WHERE t.profile=%s AND (a.receipt ? 'last_error' OR t.reason IS NOT NULL)
          GROUP BY 1 ORDER BY 1''',(profile,)).fetchall()
    workers=db.execute(f'''SELECT t.owner,count(*) FROM {SCHEMA}.rough_tasks t
          JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
          WHERE t.profile=%s AND t.status='complete' AND a.receipt->'backfill'->>'status'='identity_refreshed'
          GROUP BY 1 ORDER BY 1''',(profile,)).fetchall()
    verified=None
    if p['verify']:
        checked=db.execute(f'''WITH sample AS MATERIALIZED (
            SELECT id,payload FROM {SCHEMA}.rough_tasks
            WHERE profile=%s AND status='complete' ORDER BY queued,id LIMIT 5
          )
          SELECT count(*),count(*) FILTER (WHERE
                   (new.result->'scope')-'actors'=(prior.result->'scope')-'actors'
                   AND new.result->'shared'->'context'=prior.result->'shared'->'context'),
                 count(*) FILTER (WHERE k.scope_kind='video' AND NOT EXISTS (
                    SELECT FROM jsonb_array_elements(sample.payload->'face_links') expected
                    WHERE NOT EXISTS (SELECT FROM jsonb_array_elements(new.result->'shared'->'native_face_links') actual
                       WHERE actual->>'face_id'=expected->>'face_id' AND actual->>'person_id'=expected->>'person_id')))
          FROM sample JOIN {SCHEMA}.enrichment_result_keys k ON k.run='general-'||sample.id
          JOIN {SCHEMA}.model_results new USING(run,model,window_id)
          JOIN {SCHEMA}.result_dependencies d USING(run,model,window_id)
          JOIN {SCHEMA}.model_results prior ON (prior.run,prior.model,prior.window_id)=
                                             (d.parent_run,d.parent_model,d.parent_window)
          WHERE d.parent_run<>k.run AND d.parent_window=k.window_id''',(profile,)).fetchone()
        verified=dict(zip(('saved_scopes','preserved_descriptions_and_context','whole_videos_with_all_expected_links'),checked))
print(json.dumps({'profile':profile,'accepted_sources':seeded,'verification':verified,
    'states':[dict(zip(('state','outcome','videos','saved_scopes','model_calls','provider_starts'),r)) for r in rows],
    'saved_by_worker':dict(workers),'error_counts':errors}))
"""

WORKER_STATUS = r'''
import json,pathlib,sys
p=json.load(sys.stdin)
log=pathlib.Path(p['log'])
status=pathlib.Path('/proc')/str(p['pid'])/'stat'
try: alive=status.read_text().split(') ',1)[1][0]!='Z'
except FileNotFoundError: alive=False
lines=log.read_text(errors='replace').splitlines()[-24:] if log.exists() else []
events=[]
for line in lines:
 try: event=json.loads(line)
 except ValueError:
  if line.startswith(('ValueError:','RuntimeError:','TimeoutError:','PermissionError:','FileExistsError:')):
   events.append({'error':line[:250]})
  continue
 events.append({k:event[k] for k in ('status','stage','error') if k in event})
print(json.dumps({'alive':alive,'recent_events':events[-8:]}))
'''


def server(packet: dict) -> dict:
    """Send the frozen profile and source scope over the existing protected transport."""
    command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3','-c',SERVER])]
    result = subprocess.run(command,input=json.dumps(packet),text=True,capture_output=True,timeout=180)
    if result.returncode:
        raise SystemExit((result.stderr or 'Identity queue request failed')[-1200:])
    return json.loads(result.stdout)


def launch_piglet(source: Path, root: Path, plan: dict, *, resume: bool) -> None:
    """Stage an isolated worker in the existing Daft pod."""
    base = root / 'workers' / plan['owner']
    path = base / 'plan.json'
    seal(path,encoded(plan))
    target = base / ('resumed' if resume else 'launch')
    if (target/'detached.json').exists():
        return
    flags = ['--resume'] if resume else []
    subprocess.run([sys.executable,str(source/'run_piglet_worker.py'),'--plan',str(path),
                    '--output',str(target),'--detach',*flags],check=True)


def launch_mac(source: Path, root: Path, plan: dict, *, resume: bool) -> None:
    """Use the installed Mac Daft runtime and a stable local worker owner."""
    base = root / 'workers' / plan['owner']
    path = base / 'plan.json'
    seal(path,encoded(plan))
    marker = base / ('resumed.json' if resume else 'launch.json')
    if marker.exists():
        return
    runtime=Path(plan['config']['mps_runtime'])
    python = runtime / 'venv/bin/python'
    if not python.is_file():
        raise ValueError('mac_daft_runtime_missing')
    with (base/'worker.log').open('ab') as stream:
        child = subprocess.Popen([str(python),str(source/'general_scale_worker.py'),str(path)],
                                 stdin=subprocess.DEVNULL,stdout=stream,stderr=stream,start_new_session=True,
                                 env={**os.environ,'PYTHONPATH':str(runtime.parent/'rough-vision/rollout/otel-site')})
    seal(marker,encoded({'pid':child.pid}))


def worker_status(root: Path) -> list[dict]:
    """Read worker errors without dumping filenames, transcripts, or model text."""
    results=[]
    prefix=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),
            'exec','-i','-n','claudecodeui']
    for worker in sorted((root/'workers').glob('*')):
        service=next((worker/p for p in ('resumed','launch') if (worker/p/'detached.json').exists()),None)
        if service is None:
            marker=next((worker/p for p in ('resumed.json','launch.json') if (worker/p).exists()),None)
            if marker is not None:
                pid=json.loads(marker.read_bytes())['pid']
                process=subprocess.run(['ps','-p',str(pid),'-o','stat=','-o','command='],
                                       text=True,capture_output=True,timeout=5)
                alive=process.returncode==0 and str(worker/'plan.json') in process.stdout
                results.append({'owner':worker.name,'alive':alive,'recent_events':[]})
            continue
        launch=json.loads((service/'detached.json').read_bytes())
        deployed=json.loads((service/'deployment.json').read_bytes())
        result=subprocess.run(prefix+[deployed['pod'],'-c','implementer','--','python3','-c',WORKER_STATUS],
                              input=json.dumps(launch),text=True,capture_output=True,timeout=15)
        results.append({'owner':worker.name,**(json.loads(result.stdout) if result.returncode==0
                                              else {'state':'unavailable'})})
    return results


def main() -> None:
    """Install, seed, launch, and read a stable identity backfill campaign."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--plan',type=Path,required=True,help='Existing private adapter plan')
    parser.add_argument('--output',type=Path,required=True)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--pilot',type=int,help='Run only the first N entries as a pilot')
    mode.add_argument('--apply',action='store_true',help='Admit remaining entries and start the full worker set')
    mode.add_argument('--status',action='store_true')
    mode.add_argument('--wait',action='store_true',help='Watch durable receipts until no pending or running work remains')
    mode.add_argument('--resume',action='store_true',help='Relaunch the full set after a pod replacement')
    parser.add_argument('--piglet-workers',type=int,choices=range(1,5),default=2)
    parser.add_argument('--mac',action='store_true',help='Also launch one worker on the installed Mac Daft runtime')
    parser.add_argument('--verify',action='store_true',help='Verify saved evidence and preserved descriptions on up to five jobs')
    args=parser.parse_args()
    if args.pilot is not None and not 1<=args.pilot<=20:
        parser.error('--pilot must be 1..20')
    source=Path(__file__).resolve().parent
    root=args.output.resolve()
    manifest=json.loads(args.manifest.read_bytes())
    profile='general-identity-backfill-'+digest(manifest)[:20]
    adapter=json.loads(args.plan.read_bytes())
    adapter['server_config'].update(profile=profile,saved_sources={},refresh_assets=[],
        state_root='/var/lib/household-video/coordinator-v1/general-rough/'+profile)
    release_file=root/'release/release.json'
    if not release_file.exists():
        if args.status or args.wait or args.resume:
            raise SystemExit('Identity backfill release is not installed.')
        adapter_path=root/'adapter-plan.json'
        seal(adapter_path,encoded(adapter))
        subprocess.run([sys.executable,str(source/'install_general_scale.py'),'--plan',str(adapter_path),
                        '--output',str(root/'release')],check=True)
    release=json.loads(release_file.read_bytes())
    selected=manifest[:args.pilot] if args.pilot else manifest if args.apply else []
    request={'profile':profile,'release':release,'sources':selected,'verify':args.verify}
    if args.wait:
        previous=None
        while True:
            result=server(request)
            if result!=previous:
                print(json.dumps(result),flush=True)
                previous=result
            if not any(row['state'] in ('pending','running') for row in result['states']):
                return
            time.sleep(30)
    result=server(request)
    if args.status:
        result['workers']=worker_status(root)
    if not args.status and (args.pilot or args.resume or args.apply):
        workers = [('Piglet','pilot-drain')] if args.pilot else [
            ('Piglet',str(slot)) for slot in range(1,args.piglet_workers+1)]
        if args.mac and not args.pilot:
            workers.append(('Mac','1'))
        running={worker['owner'] for worker in worker_status(root) if worker.get('alive')} if args.resume else set()
        for host,slot in workers:
            owner=profile+'-'+host.lower()+'-'+slot
            if owner in running:
                continue
            output=('/state/rough-general/attempts/'+owner if host=='Piglet' else
                    str(root/'workers'/owner/'attempts'))
            plan={'profile':profile,'owner':owner,'physical_host':host,'config':adapter['transport_config'],
                  'release':release,'claim_id':'identity-catch-up','output':output,'kind':'general_backfill',
                  'backfill_fleet':True,'drain_max_tasks':None,'stage_kinds':['general_backfill'],'exit_when_idle':True}
            launch=launch_piglet if host=='Piglet' else launch_mac
            launch(source,root,plan,resume=args.resume)
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
