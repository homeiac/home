"""Stage and activate one additive incremental Daft backfill pilot.

The pilot transfers only a source from the approved GPS campaign whose old
leases expired before any provider start. Existing services keep their releases.
"""
import argparse
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys

from enrichment_client import Client, INSTALL, remote
from enrichment_repository import digest, encoded
from install_general_scale import FILES
from rollout_io import seal

MISSED_SOURCE = r"""
def verified_miss(db, schema, asset, run):
    row = db.execute(f'''SELECT k.run,v.source_sha256,v.binding_digest,
        coalesce(r.result#>'{{shared,context,saved_locations,0}}'<>'null'::jsonb,false),
        (SELECT count(*) FROM {schema}.result_dependencies d
         WHERE (d.run,d.model,d.window_id)=(k.run,k.model,k.window_id)
           AND d.parent_model='linked_generic_v1' AND d.parent_window<>'video'),
        (SELECT c.source_version FROM {schema}.rough_campaign_sources c WHERE c.asset=k.video_id
           AND c.source_sha256=v.source_sha256 AND c.binding_digest=v.binding_digest
           AND c.source_version IS NOT NULL ORDER BY c.updated DESC LIMIT 1)
        FROM {schema}.enrichment_result_keys k JOIN {schema}.enrichment_runs e USING(run,video_id,version_id)
        JOIN {schema}.video_versions v USING(video_id,version_id)
        JOIN {schema}.model_results r USING(run,model,window_id)
        JOIN household_video_index.partition_data n ON n.asset=k.video_id AND n.source_version=v.source_sha256
        JOIN household_video_index.provenance_data b ON b.asset=k.video_id AND b.binding_digest=v.binding_digest
        WHERE k.video_id=%s AND k.window_id='video' AND k.model='linked_generic_v1'
        ORDER BY e.committed_at DESC,k.run DESC LIMIT 1''', (asset,)).fetchone()
    if not row or row[0]!=run or row[3] or row[4]<2 or not row[5]:
        raise ValueError('approved_multichunk_location_miss_changed')
    if db.execute(f'''SELECT 1 FROM {schema}.rough_campaign_sources
        WHERE asset=%s AND profile LIKE 'general-%%' AND status IN ('pending','running') LIMIT 1''',
        (asset,)).fetchone():
        raise ValueError('source_already_has_active_campaign')
    if db.execute(f'''SELECT 1 FROM {schema}.rough_tasks t
        JOIN {schema}.rough_attempts a ON a.task=t.id
        WHERE t.asset=%s AND t.profile LIKE 'general-%%' AND t.status NOT IN ('complete','superseded')
          AND a.receipt->>'provider_started'='true' LIMIT 1''',(asset,)).fetchone():
        raise ValueError('existing_model_request_needs_reconciliation')
    return asset,row[5],row[1],row[2]
"""

STAGE = MISSED_SOURCE + r'''
import hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin)
base=pathlib.Path(p['base'])
sys.path.insert(0,str(base))
from enrichment_server import connect
from enrichment_repository import SCHEMA,digest,encoded
config=json.loads((base/'general-config.json').read_bytes())
profile=config['profile']
if not profile.startswith('general-gps-backfill-'):
    raise ValueError('approved_gps_profile_required')
with connect() as db, db.transaction():
    db.execute('SET TRANSACTION READ ONLY')
    db.execute("SET LOCAL statement_timeout='10s'")
    if p.get('miss'):
        rows=[verified_miss(db,SCHEMA,p['miss']['asset'],p['miss']['run'])]
    else:
        rows=db.execute(f"""SELECT c.asset,c.source_version,c.source_sha256,c.binding_digest
        FROM {SCHEMA}.rough_campaign_sources c
        JOIN household_video_index.partition_data n ON n.asset=c.asset AND n.source_version=c.source_sha256
        JOIN household_video_index.provenance_data b ON b.asset=c.asset AND b.binding_digest=c.binding_digest
        WHERE c.profile=%s AND c.status='pending' AND c.reason='gps_backfill_preflight'
        AND EXISTS(SELECT 1 FROM {SCHEMA}.rough_tasks t WHERE t.profile=c.profile AND t.asset=c.asset
                   AND t.kind='general_backfill')
        AND NOT EXISTS(SELECT 1 FROM {SCHEMA}.rough_tasks t WHERE t.profile=c.profile AND t.asset=c.asset
            AND (t.kind NOT IN ('general_prepare','general_backfill') OR t.status NOT IN ('pending','running')
                 OR (t.status='running' AND coalesce(t.deadline,1e16)>=extract(epoch FROM now()))))
        AND NOT EXISTS(SELECT 1 FROM {SCHEMA}.rough_tasks t JOIN {SCHEMA}.rough_attempts a ON a.task=t.id
            WHERE t.profile=c.profile AND t.asset=c.asset AND a.receipt->>'provider_started'='true')
        ORDER BY c.updated,c.asset LIMIT 8""",(profile,)).fetchall()
bindings=config.get('refresh_bindings',{})
row=next((row for row in rows if row[0] in config['refresh_assets']
            and list(row[2:])==bindings.get(row[0])),None)
if row is None:
    raise ValueError('no_approved_unstarted_gps_source')
asset,version,sha,binding=row
identity=[profile,asset,sha,binding]
if p.get('miss'):identity.append(p['miss'])
pilot='general-gps-backfill-incremental-'+digest(identity)[:20]
config.update(profile=pilot,refresh_assets=[asset],refresh_bindings={asset:[sha,binding]},
              incremental_summaries=True,still_fawn_pages=False,
              state_root=str(pathlib.Path(config['state_root']).parent/pilot))
files={**p['files'],'general-config.json':encoded(config).decode()}
result=subprocess.run([p['runtime'],'-c',p['install']],
    input=json.dumps({'files':files,'digest':digest(files)}),text=True,capture_output=True,check=True)
release=json.loads(result.stdout)
release.update(entrypoint='general_scale_server.py',incremental_summaries=True)
print(json.dumps({'source_profile':profile,'profile':pilot,'asset':asset,
                  'binding':{'source_version':version,'source_sha256':sha,'binding_digest':binding},
                  'release':release,'miss':p.get('miss')}))
'''

TRANSFER = r'''
import json,sys,time
p=json.load(sys.stdin)
sys.path.insert(0,p['release']['root'])
from enrichment_server import connect
from enrichment_repository import SCHEMA,digest
from general_scale_queue import GeneralQueue

asset=p['asset'];old=p['source_profile'];new=p['profile'];bound=p['binding']
expected=(bound['source_version'],bound['source_sha256'],bound['binding_digest'])
with connect() as db,db.transaction():
    db.execute("SET LOCAL statement_timeout='10s'")
    db.execute("SET LOCAL lock_timeout='2s'")
    source=db.execute(f"""SELECT source_version,source_sha256,binding_digest,status,reason
        FROM {SCHEMA}.rough_campaign_sources WHERE profile=%s AND asset=%s FOR UPDATE NOWAIT""",
        (old,asset)).fetchone()
    if source==(*expected,'superseded',new):
        exists=db.execute(f'SELECT 1 FROM {SCHEMA}.rough_campaign_sources WHERE profile=%s AND asset=%s',
            (new,asset)).fetchone()
        if not exists:raise ValueError('transferred_source_missing')
        print(json.dumps({'transferred':1,'replayed':True}))
        sys.exit(0)
    if source!=(*expected,'pending','gps_backfill_preflight'):
        raise ValueError('source_no_longer_exclusively_eligible')
    tasks=db.execute(f"""SELECT id,kind,status,deadline FROM {SCHEMA}.rough_tasks
        WHERE profile=%s AND asset=%s ORDER BY id FOR UPDATE NOWAIT""",(old,asset)).fetchall()
    if not tasks or not any(t[1]=='general_backfill' for t in tasks) or any(
        kind not in ('general_prepare','general_backfill') or status not in ('pending','running')
        or (status=='running' and (deadline is None or deadline>=time.time())) for _,kind,status,deadline in tasks):
        raise ValueError('old_task_is_live_or_has_publications')
    if db.execute(f"""SELECT 1 FROM {SCHEMA}.rough_attempts
        WHERE task=ANY(%s) AND receipt->>'provider_started'='true' LIMIT 1""",
        ([task[0] for task in tasks],)).fetchone():
        raise ValueError('old_model_request_already_started')
    current=db.execute("""SELECT n.source_version,b.binding_digest FROM household_video_index.partition_data n
        JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s FOR SHARE OF n,b""",
        (asset,)).fetchone()
    if current!=expected[1:]:raise ValueError('source_revision_changed')
    q=GeneralQueue(db,new)
    now=time.time()
    db.execute(f"""INSERT INTO {SCHEMA}.rough_campaign_sources
        VALUES(%s,%s,%s,%s,%s,'pending','gps_backfill_preflight',%s)""",(new,asset,*expected,now))
    payload={'asset':asset,**bound,'scope_id':'gps-backfill'}
    q.task(asset,'general_backfill','gps-backfill',{**payload,'input_digest':digest(payload)})
    db.execute(f"""UPDATE {SCHEMA}.rough_tasks SET status='superseded',reason=%s,updated=%s
        WHERE id=ANY(%s)""",(new,now,[task[0] for task in tasks]))
    db.execute(f"""UPDATE {SCHEMA}.rough_campaign_sources SET status='superseded',reason=%s,updated=%s
        WHERE profile=%s AND asset=%s""",(new,now,old,asset))
print(json.dumps({'transferred':1,'expired_or_pending_tasks_superseded':len(tasks)}))
'''


ADMIT_MISS = MISSED_SOURCE + r'''
import json,sys,time
p=json.load(sys.stdin)
sys.path.insert(0,p['release']['root'])
from enrichment_server import connect
from enrichment_repository import SCHEMA,digest
from general_scale_queue import GeneralQueue
asset=p['asset'];profile=p['profile'];bound=p['binding']
expected=(bound['source_version'],bound['source_sha256'],bound['binding_digest'])
with connect() as db,db.transaction():
    db.execute("SET LOCAL statement_timeout='10s'")
    db.execute("SET LOCAL lock_timeout='2s'")
    current=db.execute("""SELECT n.source_version,b.binding_digest FROM household_video_index.partition_data n
        JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s FOR UPDATE OF n NOWAIT""",
        (asset,)).fetchone()
    if current!=expected[1:]:raise ValueError('source_revision_changed')
    existing=db.execute(f"""SELECT source_version,source_sha256,binding_digest FROM {SCHEMA}.rough_campaign_sources
        WHERE asset=%s AND profile=%s""",(asset,profile)).fetchone()
    if existing is not None:
        if existing!=expected:raise ValueError('admission_replay_binding_changed')
        print(json.dumps({'admitted':1,'replayed':True}))
        sys.exit(0)
    revision=verified_miss(db,SCHEMA,asset,p['miss']['run'])
    if revision[1:]!=expected:raise ValueError('miss_binding_changed')
    db.execute(f"""INSERT INTO {SCHEMA}.rough_campaign_sources
        VALUES(%s,%s,%s,%s,%s,'pending','gps_backfill_preflight',%s)""",(profile,asset,*expected,time.time()))
    payload={'asset':asset,**bound,'scope_id':'gps-backfill'}
    GeneralQueue(db,profile).task(asset,'general_backfill','gps-backfill',
                                 {**payload,'input_digest':digest(payload)})
print(json.dumps({'admitted':1,'previous_campaign_preserved':True}))
'''


STATUS = r'''
import json,sys
p=json.load(sys.stdin)
sys.path.insert(0,p['release']['root'])
from enrichment_server import connect
from enrichment_repository import SCHEMA
with connect() as db,db.transaction():
    db.execute('SET TRANSACTION READ ONLY')
    db.execute("SET LOCAL statement_timeout='8s'")
    cohort=db.execute(f"""SELECT profile,status FROM {SCHEMA}.rough_campaign_sources
        WHERE profile IN (%s,%s) AND asset=%s""",(p['source_profile'],p['profile'],p['asset'])).fetchall()
    phases=db.execute(f"""SELECT t.kind,t.status,t.payload->'summary_revision'->>'mode',
        t.payload->'summary_revision'->'final',t.payload->'summary_revision'->'completed_witness_frames',
        a.receipt->'publication'->'new_model_calls',a.receipt->'last_error'->>'type',
        coalesce(a.receipt->>'provider_started'='true',false)
        FROM {SCHEMA}.rough_tasks t LEFT JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
        WHERE t.profile=%s AND t.asset=%s ORDER BY t.queued,t.id""",(p['profile'],p['asset'])).fetchall()
    publications=db.execute(f"""SELECT k.model,r.result#>>'{{summary_revision,impact,decision}}',
        (SELECT count(*) FROM {SCHEMA}.result_dependencies d WHERE d.run=k.run AND d.model=k.model
             AND d.window_id=k.window_id AND d.parent_model='linked_generic_v1'),
        (SELECT count(*) FROM jsonb_array_elements(r.result->'child_revisions') child
             WHERE child->>'status'='complete'),
        n.source_version=v.source_sha256 AND b.binding_digest=v.binding_digest
        FROM {SCHEMA}.rough_tasks t JOIN {SCHEMA}.enrichment_result_keys k ON k.run='general-'||t.id
        JOIN {SCHEMA}.model_results r USING(run,model,window_id)
        JOIN {SCHEMA}.video_versions v USING(video_id,version_id)
        JOIN household_video_index.partition_data n ON n.asset=k.video_id
        JOIN household_video_index.provenance_data b ON b.asset=k.video_id
        WHERE t.profile=%s AND t.asset=%s AND t.kind='general_video' AND k.window_id='video'
          AND k.model IN ('linked_generic_v1','linked_generic_video_draft_v1')
        ORDER BY t.updated""",(p['profile'],p['asset'])).fetchall()
    fields=('stage','status','revision_mode','final_revision','witness_frames','saved_model_calls',
            'last_error','provider_started')
    publication_fields=('model','impact','typed_child_links','completed_children','source_current')
    print(json.dumps({'cohorts':dict(cohort),'tasks':[dict(zip(fields,row)) for row in phases],
                      'publications':[dict(zip(publication_fields,row)) for row in publications]}))
'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True, type=PurePosixPath,
                        help='Existing Piglet coordinator release directory for the approved GPS campaign')
    parser.add_argument('--server-python', required=True, type=PurePosixPath)
    parser.add_argument('--output', required=True, type=Path, help='Private local rollout receipt directory')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--activate', action='store_true', help='Transfer the selected source and start a bounded worker')
    action.add_argument('--status', action='store_true', help='Read pilot stage counts and receipts without changing work')
    parser.add_argument('--approved-miss', type=Path,
                        help='Private JSON with asset and run for a confirmed missed multi-chunk summary')
    args = parser.parse_args()
    miss = json.loads(args.approved_miss.read_bytes()) if args.approved_miss else None
    if miss:
        from uuid import UUID
        miss = {'asset': str(UUID(miss['asset'])), 'run': miss['run']}
    root = args.output.resolve()
    staged = root/'selection.json'
    if args.status:
        print(json.dumps(remote('pumped-piglet', STATUS, json.loads(staged.read_bytes())), indent=2))
        return
    if not staged.exists():
        source = Path(__file__).resolve().parent
        files = {name: (source/name).read_text() for name in FILES}
        selection = remote('pumped-piglet', STAGE, {'base': str(args.base), 'runtime': str(args.server_python),
                                                     'install': INSTALL, 'files': files, 'miss': miss})
        seal(staged, encoded(selection))
    selection = json.loads(staged.read_bytes())
    if selection.get('miss') != miss:
        raise SystemExit('Use the matching approved-miss file for this staged release.')
    config = {'server_python': str(args.server_python)}
    with Client(config,selection['release']) as client:
        client.response_timeout = 45
        eligible = client.call('location_preflight',asset=selection['asset'])['result']['eligible']
    if not eligible:
        raise SystemExit('The candidate has no usable recorded location. Existing work was not transferred.')
    worker = {'config':config,'release':selection['release'],'profile':selection['profile'],
              'owner':selection['profile']+'-piglet','physical_host':'Piglet','kind':'general_chunk',
              'output':'/state/rough-general/attempts/'+selection['profile'],
              'drain_max_tasks':None,'backfill_fleet':True,'exit_when_idle':True}
    plan = root/'worker-plan.json'
    seal(plan, encoded(worker))
    entry = Path(__file__).with_name('run_piglet_worker.py')
    stage = [sys.executable,str(entry),'--plan',str(plan),'--output',str(root/'worker-stage')]
    if not (root/'worker-stage'/'command.json').exists():
        subprocess.run([*stage,'--stage-only'],check=True)
    if args.activate:
        transfer = root/'transfer.json'
        if not transfer.exists():
            operation = ADMIT_MISS if selection.get('miss') else TRANSFER
            seal(transfer,encoded(remote('pumped-piglet',operation,selection)))
        worker_receipt = root/'worker-live'/'detached.json'
        if not worker_receipt.exists():
            subprocess.run([*stage[:-1],str(root/'worker-live'),'--detach'],check=True)
    print(json.dumps({'profile':selection['profile'],'source_count':1,
                      'incremental_summaries':True,'activated':args.activate}))


if __name__ == '__main__':
    main()
