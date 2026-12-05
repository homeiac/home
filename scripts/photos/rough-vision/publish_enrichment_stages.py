"""Append finite stage receipts to the existing evaluation index, with exact replay."""
import base64
import json
import sys
from pathlib import Path
from rollout_contract import encoded
from rollout_io import pin, seal
from bundle_transfer import SAVE
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

PUBLISH = r'''
import contextlib,hashlib,io,json,pathlib,sys,time
p=json.load(sys.stdin);root=pathlib.Path(p['root']);sys.path.insert(0,str(root))
from rollout_io import pin,seal
from rollout_contract import encoded
from enrichment_stages import project,digest,json_equal
manifest=json.loads((root/'manifest.json').read_bytes())
if pin(root/'manifest.json')!=p['digest']:raise ValueError('manifest_digest')
for name,sha in manifest['files'].items():
 if pathlib.Path(name).name!=name or pin(root/name)!=sha:raise ValueError('manifest_file')
request=json.loads((root/'stage-request.json').read_bytes())
def generic_read():
 old=sys.stdin;out=io.StringIO()
 try:
  sys.stdin=io.StringIO(json.dumps({'server_script':p['server_script'],'run':request['generic_run']}))
  with contextlib.redirect_stdout(out):exec((root/'generic-read.py').read_text(),{})
 finally:sys.stdin=old
 return json.loads(out.getvalue())
query=generic_read();inp=json.loads((root/'input.json').read_bytes());policy=json.loads((root/'policy.json').read_bytes())
parent=pathlib.Path(query['host_root']);parent_manifest=json.loads((parent/'manifest.json').read_bytes())
if pin(parent/'input.json')!=pin(root/'input.json') or parent_manifest['files']['input.json']!=pin(root/'input.json'):raise ValueError('parent_input_binding')
projection=project(inp,query,policy)
if digest(projection)!=digest(json.loads((root/'projection.json').read_bytes())):raise ValueError('live_projection_replay')
sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store
database,_=rollout_store.native();run='general-stages-'+p['digest'];model='general_context_decision_specific_v1'
sha=hashlib.sha256(encoded(projection)).hexdigest()
meta={'schema':'general-enrichment-stages-v1','asset':inp['asset'],'source_sha256':inp['source_sha256'],
 'binding_digest':inp['binding_digest'],'host_root':str(root),'manifest_sha256':p['digest'],
 'projection_sha256':sha,'generic_run':query['run'],'generic_original_sha256':query['projection_sha256'],
 'policy_sha256':pin(root/'policy.json'),'scale':False,'new_model_calls':0,'current_pointers_changed':False}
with database() as db:
 from psycopg.types.json import Jsonb
 # Exact saved specialist evidence is checked against PG, not trusted from metadata alone.
 saved=inp['specialist_enrichment']['results']
 for row in saved.get('reviewed_current',[]) if isinstance(saved,dict) else []:
  actual=db.execute('SELECT evidence,source_sha256,binding_digest FROM household_video_action_evaluation.rough_visibility_results WHERE digest=%s',(row['digest'],)).fetchone()
  if actual is None or not json_equal(actual[0],row['evidence']) or actual[1:]!=(inp['source_sha256'],inp['binding_digest']):raise ValueError('specialist_pg_binding')
 current=db.execute('SELECT n.source_version,b.binding_digest FROM household_video_index.partitions n JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s',(inp['asset'],)).fetchone()
 if current!=(inp['source_sha256'],inp['binding_digest']):raise ValueError('source_changed')
 db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))',(run,))
 seal(root/'host-validated.json',encoded(projection));seal(root/'host-receipt.json',encoded(meta))
 db.execute('INSERT INTO household_video_action_evaluation.model_runs(run,manifest) VALUES(%s,%s) ON CONFLICT DO NOTHING',(run,Jsonb(meta)))
 if db.execute('SELECT manifest FROM household_video_action_evaluation.model_runs WHERE run=%s',(run,)).fetchone()!=(meta,):raise ValueError('run_conflict')
 db.execute('INSERT INTO household_video_action_evaluation.model_results(run,model,window_id,result,receipt_sha256) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',(run,model,'video-and-clips',Jsonb(projection),sha))
 row=db.execute('SELECT result,receipt_sha256 FROM household_video_action_evaluation.model_results WHERE run=%s AND model=%s AND window_id=%s',(run,model,'video-and-clips')).fetchone()
 if row is None or not json_equal(row[0],projection) or row[1]!=sha:raise ValueError('result_conflict')
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 row=db.execute('SELECT result,receipt_sha256 FROM household_video_action_evaluation.model_results WHERE run=%s AND model=%s AND window_id=%s',(run,model,'video-and-clips')).fetchone()
 if row is None or not json_equal(row[0],projection) or row[1]!=sha:raise ValueError('fresh_readback')
# Recheck original generic source fence after commit; no success ACK for stale input.
generic_read()
ack={'run':run,'model':model,'host_root':str(root),'projection_sha256':sha,'generic_run':query['run'],
 'scopes':len(projection['decisions']),'reused_specialist_scopes':sum(d['disposition']=='compatible_reuse' for d in projection['decisions']),
 'fresh_readback':True,'scale':False,'current_pointers_changed':False,'new_model_calls':0}
if (root/'pg-ack.json').exists():
 prior=json.loads((root/'pg-ack.json').read_bytes())
 if {k:v for k,v in prior.items() if k!='observed'}!=ack:raise ValueError('ack_identity_conflict')
 ack=prior
else:ack['observed']=time.time()
seal(root/'pg-ack.json',encoded(ack));print(json.dumps(ack))
'''

READ = r'''
import hashlib,json,pathlib,sys,time
p=json.load(sys.stdin);sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store
database,_=rollout_store.native()
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 row=db.execute("SELECT r.result,r.receipt_sha256,m.manifest FROM household_video_action_evaluation.model_results r JOIN household_video_action_evaluation.model_runs m USING(run) WHERE r.run=%s AND r.model='general_context_decision_specific_v1' AND r.window_id='video-and-clips'",(p['run'],)).fetchone()
 if row is None:raise ValueError('stage_run_missing')
 value,sha,meta=row;root=pathlib.Path(meta['host_root']);sys.path.insert(0,str(root))
 from enrichment_stages import json_equal
 raw=(root/'host-validated.json').read_bytes()
 if hashlib.sha256(raw).hexdigest()!=sha or not json_equal(json.loads(raw),value):raise ValueError('stage_stored_digest')
 current=db.execute('SELECT n.source_version,b.binding_digest FROM household_video_index.partitions n JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s',(value['asset'],)).fetchone()
 if current!=(value['source_sha256'],value['binding_digest']):raise ValueError('stage_source_changed')
 print(json.dumps({'observed':time.time(),'run':p['run'],'source_current':True,'result':value,'receipt_sha256':sha,'host_root':str(root),
  'publication_state':'saved','stage_state_overrides':{'source':'verified','frames':'completed','save':'completed'},
  'state_basis':'Fresh source-version/evidence match and committed receipt verification. The saved run read recorded frame data; no new source decode or image read is claimed.'}))
'''

def publish(root: Path, config: dict, clock) -> dict:
    """Transfer an immutable bundle, replay server guards, and return committed ACK."""
    for name in ('enrichment_stages.py','rollout_io.py','rollout_contract.py','publish_enrichment_stages.py'):
        seal(root/name,Path(__file__).with_name(name).read_bytes())
    files={p.name:p.read_bytes() for p in root.iterdir() if p.is_file() and p.name in
           {'input.json','policy.json','stage-request.json','projection.json','generic-read.py',
            'enrichment_stages.py','rollout_io.py','rollout_contract.py','publish_enrichment_stages.py'}}
    manifest={'schema':'general-stage-bundle-v1','files':{n:__import__('hashlib').sha256(raw).hexdigest() for n,raw in files.items()}}
    seal(root/'publication-manifest.json',encoded(manifest));sha=pin(root/'publication-manifest.json')
    with clock.span('save.transfer_and_host_fsync'):
        items=[{'name':n,'sha256':manifest['files'][n],'data':base64.b64encode(raw).decode()} for n,raw in files.items()]
        for i in range(0,len(items),8):remote('pumped-piglet',SAVE,{'digest':sha,'files':items[i:i+8]})
        staged=remote('pumped-piglet',SAVE,{'digest':sha,'manifest':manifest})
    wrapper='import json,subprocess,sys;p=json.load(sys.stdin);r=subprocess.run([p["python"],"-c",p["code"]],input=json.dumps(p["packet"]),text=True,capture_output=True);sys.stdout.write(r.stdout);sys.stderr.write(r.stderr);sys.exit(r.returncode)'
    with clock.span('save.remote_validation_commit_readback'):
        ack=remote('pumped-piglet',wrapper,{'python':config['server_python'],'code':PUBLISH,
            'packet':{'root':staged['root'],'digest':sha,'server_script':config['server_script']}})
    seal(root/'server-receipt.json',encoded(ack));return ack
