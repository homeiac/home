"""Retry one definitively rejected incremental review with the corrected schema.

Uses the original signed worker receipt and exact claim, preserves prior chunks
and drafts, and never retries a provider request whose outcome is unknown.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

from enrichment_client import Client, INSTALL, remote
from enrichment_repository import encoded
from install_general_scale import FILES
from rollout_io import seal

PROOF = r'''
import hashlib,json,pathlib,sys
p=json.load(sys.stdin)
root=pathlib.Path(p['output'])
running=pathlib.Path('/proc')/str(p['pid'])/'cmdline'
if running.exists() and p['worker_root'].encode() in running.read_bytes():
    raise ValueError('pilot_worker_has_not_exited')
found=[]
for path in root.glob('attempts/*/general_video/task.json'):
    task=json.loads(path.read_bytes())
    revision=task['payload'].get('summary_revision',{})
    folder=path.parent
    if not (revision.get('final') and revision['mode']=='review'
            and (folder/'stage-result.json').exists() and not (folder/'publication.json').exists()):
        continue
    stage=json.loads((folder/'stage-result.json').read_bytes())
    if stage['status']!='held':continue
    provider=folder/'provider'
    receipt=json.loads((provider/'result.json').read_bytes())
    def checked(file,key):
        raw=(provider/file).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=receipt[key]:
            raise ValueError('provider_receipt_hash_mismatch')
        return raw
    if receipt['exit']!=1 or receipt.get('usage') is not None:
        raise ValueError('provider_rejection_not_proven')
    request=json.loads(checked('request.json','request_sha256'))
    checked('answer.json','answer_sha256')
    events=checked('events.jsonl','events_sha256')
    checked('stderr.txt','stderr_sha256')
    messages=[json.loads(line) for line in events.splitlines() if line.startswith(b'{')]
    failures=[row['error']['message'] for row in messages if row['type']=='turn.failed']
    if (any(row['type']=='turn.completed' for row in messages) or len(failures)!=1
            or not all(marker in failures[0] for marker in ('invalid_json_schema','uniqueItems','summary_impact'))):
        raise ValueError('specific_pre_generation_schema_rejection_required')
    schema=provider/'schema.json'
    schema_digest=hashlib.sha256(schema.read_bytes()).hexdigest()
    if request['files']['schema.json']!=schema_digest:
        raise ValueError('review_schema_digest_mismatch')
    found.append({'task':task['id'],'lease':task['lease'],'owner':task['owner'],
                  'profile':p['profile'],'asset':task['asset'],'schema_sha256':schema_digest,
                  'events_sha256':receipt['events_sha256']})
review,=found
print(json.dumps(review))
'''

STAGE = r'''
import json,pathlib,subprocess,sys
p=json.load(sys.stdin)
base=pathlib.Path(p['base'])
sys.path.insert(0,str(base))
from enrichment_repository import digest,encoded
config=json.loads((base/'general-config.json').read_bytes())
if config['profile']!=p['profile'] or not config['incremental_summaries']:
    raise ValueError('incremental_profile_mismatch')
files={**p['files'],'general-config.json':encoded(config).decode()}
result=subprocess.run([p['runtime'],'-c',p['install']],
    input=json.dumps({'files':files,'digest':digest(files)}),text=True,capture_output=True,check=True)
release=json.loads(result.stdout)
release.update(entrypoint='general_scale_server.py',incremental_summaries=True)
print(json.dumps(release))
'''

FENCE = r'''
import hashlib,json,pathlib,sys,time
p=json.load(sys.stdin);proof=p['proof']
sys.path.insert(0,p['release']['root'])
from enrichment_server import connect
from enrichment_repository import SCHEMA
from general_scale_queue import GeneralQueue
with connect() as db,db.transaction():
    from psycopg.types.json import Jsonb
    db.execute("SET LOCAL lock_timeout='2s'")
    db.execute("SET LOCAL statement_timeout='8s'")
    row=db.execute(f"""SELECT t.status,t.reason,t.payload,a.receipt FROM {SCHEMA}.rough_tasks t
        JOIN {SCHEMA}.rough_attempts a ON t.lease=a.lease
        WHERE t.id=%s AND t.lease=%s AND t.owner=%s AND t.profile=%s AND t.asset=%s
            AND t.kind='general_video' FOR UPDATE OF t,a NOWAIT""",
        tuple(proof[key] for key in ('task','lease','owner','profile','asset'))).fetchone()
    if not row:raise ValueError('held_claim_changed')
    status,reason,payload,receipt=row
    if status=='superseded' and reason=='rejected_summary_review_schema':
        print(json.dumps({'superseded':1,'replayed':True}));sys.exit(0)
    revision=payload.get('summary_revision',{})
    q=GeneralQueue(db,proof['profile'])
    if not (status in ('running','reconciliation_required') and revision.get('final')
            and revision.get('mode')=='review' and receipt.get('provider_started')
            and q.source_current(proof['asset'],payload)):
        raise ValueError('held_review_changed')
    if hashlib.sha256((pathlib.Path(payload['root'])/'schema.json').read_bytes()).hexdigest()!=proof['schema_sha256']:
        raise ValueError('held_review_schema_changed')
    if db.execute(f'SELECT 1 FROM {SCHEMA}.enrichment_runs WHERE run=%s',('general-'+proof['task'],)).fetchone():
        raise ValueError('review_already_published')
    receipt={**receipt,'schema_rejection':{'code':'invalid_json_schema','events_sha256':proof['events_sha256']}}
    db.execute(f"""UPDATE {SCHEMA}.rough_attempts SET status='superseded',receipt=%s,updated=%s
        WHERE lease=%s""",(Jsonb(receipt),time.time(),proof['lease']))
    db.execute(f"""UPDATE {SCHEMA}.rough_tasks SET status='superseded',reason='rejected_summary_review_schema',
        updated=%s WHERE id=%s""",(time.time(),proof['task']))
print(json.dumps({'superseded':1,'prior_publications_retained':True}))
'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--activate', action='store_true')
    args = parser.parse_args()
    original = json.loads((args.pilot/'worker-plan.json').read_bytes())
    stage = json.loads((args.pilot/'worker-stage/deployment.json').read_bytes())
    live = json.loads((args.pilot/'worker-live/detached.json').read_bytes())
    config = original['config']
    root = args.output.resolve()
    proof_path, release_path = root/'proof.json', root/'release.json'
    if not proof_path.exists():
        kube = ['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'-n','claudecodeui']
        uid = subprocess.check_output(kube+['get','pod',stage['pod'],'-o','jsonpath={.metadata.uid}'],
                                      text=True,timeout=12)
        if uid != stage['pod_uid']:
            raise ValueError('pilot_pod_identity_changed')
        proof = subprocess.check_output(kube+['exec','-i',stage['pod'],'-c','implementer','--',
            'python3','-c',PROOF], input=json.dumps({'output':original['output'],'pid':live['pid'],
            'profile':original['profile'],'worker_root':stage['root']}),text=True,timeout=30)
        seal(proof_path,encoded(json.loads(proof)))
    proof = json.loads(proof_path.read_bytes())
    if not release_path.exists():
        here = Path(__file__).resolve().parent
        release = remote('pumped-piglet',STAGE,{'base':original['release']['root'],'profile':original['profile'],
            'files':{name:(here/name).read_text() for name in FILES},'install':INSTALL,
            'runtime':config['server_python']})
        seal(release_path,encoded(release))
    release = json.loads(release_path.read_bytes())
    with Client(config,release):
        pass
    worker = {**original,'release':release,'owner':original['owner']+'-review2',
              'output':original['output']+'-review2'}
    plan = root/'worker-plan.json'
    seal(plan, encoded(worker))
    run = [sys.executable,str(Path(__file__).with_name('run_piglet_worker.py')),'--plan',str(plan),'--output']
    if not (root/'worker-stage/command.json').exists():
        subprocess.run([*run,str(root/'worker-stage'),'--stage-only'],check=True)
    if args.activate:
        fence = root/'fence.json'
        if not fence.exists():
            try:
                result = remote('pumped-piglet',FENCE,{'proof':proof,'release':release})
            except subprocess.CalledProcessError as error:
                raise SystemExit((error.stderr or 'Could not fence the schema rejection')[-900:]) from None
            seal(fence,encoded(result))
        if not (root/'worker-live/detached.json').exists():
            subprocess.run([*run,str(root/'worker-live'),'--detach'],check=True)
    print(json.dumps({'rejected_reviews':1,'activated':args.activate}))


if __name__ == '__main__':
    main()
