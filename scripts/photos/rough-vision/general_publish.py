"""Finite generic-layer publication in the existing evaluation index, no new queue."""
import argparse,base64,json,sys,time
from pathlib import Path
from rollout_io import pin,seal
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
from bundle_transfer import SAVE

PUBLISH=r'''
import hashlib,json,pathlib,sys,time
p=json.load(sys.stdin);root=pathlib.Path(p['root']);sys.path.insert(0,str(root))
from rollout_io import pin,seal
from rollout_contract import encoded
from binding import schema
from projection_binding import project
manifest=json.loads((root/'manifest.json').read_bytes())
if pin(root/'manifest.json')!=p['digest']:raise ValueError('manifest_digest')
for name,sha in manifest['files'].items():
 if pathlib.Path(name).name!=name or pin(root/name)!=sha:raise ValueError('immutable_file_binding')
runtime=json.loads((root/'validator-runtime.json').read_bytes());overlay=pathlib.Path(runtime['root']);receipt=overlay.parent/'receipt.json'
if pin(receipt)!=runtime['receipt_sha256']:raise ValueError('validator_runtime_receipt')
for name,sha in json.loads(receipt.read_bytes())['files'].items():
 if pin(overlay/name)!=sha:raise ValueError('validator_runtime_file')
sys.path.insert(0,str(overlay))
from general_validation import validate
proof=validate(root);inp=json.loads((root/'input.json').read_bytes());native=json.loads((root/'native-input.json').read_bytes());spec=native['spec']
request=json.loads((root/'request.json').read_bytes());result=json.loads((root/'result.json').read_bytes())
if result['exit'] or result['request_sha256']!=pin(root/'request.json'):raise ValueError('request_execution')
for name,sha in request['files'].items():
 if pathlib.Path(name).name!=name or pin(root/name)!=sha:raise ValueError('executed_request_pin')
for name in ('answer','events','stderr'):
 file={'answer':'answer.json','events':'events.jsonl','stderr':'stderr.txt'}[name]
 if result[name+'_sha256']!=pin(root/file):raise ValueError('provider_response_pin')
if json.loads((root/'schema.json').read_bytes())!=schema():raise ValueError('executed_schema')
import jsonschema
answer=json.loads((root/'answer.json').read_bytes());jsonschema.validate(answer,schema());projection=project(answer,inp)
if projection!=json.loads((root/'published-projection.json').read_bytes()):raise ValueError('projection_replay')
if (root/'rebind-receipt.json').exists():
 rb=json.loads((root/'rebind-receipt.json').read_bytes())
 for key,name in [('original_binding_sha256','binding.py'),('successor_binding_sha256','projection_binding.py'),('input_sha256','input.json'),('answer_sha256','answer.json'),('projection_sha256','published-projection.json')]:
  if rb[key]!=pin(root/name):raise ValueError('rebind_lineage')
elif pin(root/'binding.py')!=pin(root/'projection_binding.py') or pin(root/'published-projection.json')!=pin(root/'projection.json'):raise ValueError('undeclared_rebind')
sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store as native_store
database,snapshot=native_store.native();jobs,stages=snapshot();job=next(j for j in jobs if j['asset']==inp['asset'])
run='general-rough-'+p['digest'];model='luna_generic_rough_v1'
reviews={name:json.loads((root/name).read_bytes()) for name in manifest['files'] if name.startswith('review-') and name.endswith('.json')}
annotations=[]
for name,review in reviews.items():
 for finding in review.get('concrete_contradictions',[]):
  if finding['asset']!=inp['asset']:continue
  scope=next(s for s in projection['scopes'] if s['id']==finding['scope'])
  actor=next(a for a in scope['actors'] if a['track']==finding['track'])
  if actor[finding['field']]['value']!=finding['value']:raise ValueError('review_claim_binding')
  annotations.append({**finding,'review_file':name,'review_sha256':pin(root/name)})
with database() as db:
 from psycopg.types.json import Jsonb
 current=native_store.source_spec(job,stages.get((job['asset'],job['source_version']),[]),spec['profile'],db)
 if current!=spec:raise ValueError('current_native_source_fence')
 for row in native['actions']:
  actual=db.execute('SELECT evidence,source_sha256,binding_digest FROM household_video_action_results WHERE digest=%s',(row['digest'],)).fetchone()
  if actual!=(row['evidence'],inp['source_sha256'],inp['binding_digest']):raise ValueError('saved_action_authority')
 needed={f['face_id'] for f in inp['face_links']}
 for face,receipt,observed in native['faces']:
  if face['face_id'] not in needed:continue
  actual=db.execute('SELECT evidence,receipt_sha256 FROM household_video_native_faces WHERE asset=%s AND source_version=%s AND face_id=%s',(inp['asset'],inp['source_version'],face['face_id'])).fetchone()
  if actual!=(face,receipt):raise ValueError('current_native_face_fence')
 specialist=native['existing_specialist_results']
 if isinstance(specialist,dict):
  for row in specialist.get('reviewed_current',[]):
   actual=db.execute('SELECT evidence FROM household_video_action_evaluation.rough_visibility_results WHERE digest=%s',(row['digest'],)).fetchone()
   if actual!=(row['evidence'],) or row['source_sha256']!=inp['source_sha256'] or row['binding_digest']!=inp['binding_digest']:raise ValueError('specialist_source_binding')
 db.execute('SELECT pg_advisory_xact_lock(hashtext(%s))',(run,))
 meta={'asset':inp['asset'],'source_version':inp['source_version'],'source_sha256':inp['source_sha256'],'binding_digest':inp['binding_digest'],'host_root':str(root),'manifest_sha256':p['digest'],'projection_sha256':hashlib.sha256(encoded(projection)).hexdigest(),'schema':'generic-rough-v1','scale':False,'canonical_completion_credit':0,'current_policy':'explicit immutable evaluation run; all existing current pointers preserved','input_validation':proof,'model_requested':request['model_requested'],'resolved_model_revision':None,'semantic_state':'candidate pending independent output review','face_link_state':'native IDs; unique containment candidates; no named identity inferred'}
 meta['review_files']={name:pin(root/name) for name in reviews};meta['review_annotations']=annotations
 meta['semantic_state']='rough candidates with attached bounded review; not calibrated accuracy'
 seal(root/'host-validated.json',encoded(projection));seal(root/'host-receipt.json',encoded(meta))
 db.execute('INSERT INTO household_video_action_evaluation.model_runs(run,manifest) VALUES(%s,%s) ON CONFLICT DO NOTHING',(run,Jsonb(meta)))
 if db.execute('SELECT manifest FROM household_video_action_evaluation.model_runs WHERE run=%s',(run,)).fetchone()!=(meta,):raise ValueError('run_conflict')
 # One combined source result preserves global metadata and per-chunk sets together.
 value=projection;sha=hashlib.sha256(encoded(value)).hexdigest()
 db.execute('INSERT INTO household_video_action_evaluation.model_results(run,model,window_id,result,receipt_sha256) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',(run,model,'video-and-chunks',Jsonb(value),sha))
 if db.execute('SELECT result,receipt_sha256 FROM household_video_action_evaluation.model_results WHERE run=%s AND model=%s AND window_id=%s',(run,model,'video-and-chunks')).fetchone()!=(value,sha):raise ValueError('result_conflict')
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 row=db.execute('SELECT result,receipt_sha256 FROM household_video_action_evaluation.model_results WHERE run=%s AND model=%s',(run,model)).fetchone()
 if row!=(projection,sha):raise ValueError('fresh_committed_readback')
ack={'run':run,'model':model,'host_root':str(root),'manifest_sha256':p['digest'],'projection_sha256':sha,'scopes':len(projection['scopes']),'native_face_links':len(projection['native_face_links']),'fresh_connection_readback':True,'current_pointers_changed':False,'scale':False}
if (root/'pg-ack.json').exists():
 prior=json.loads((root/'pg-ack.json').read_bytes())
 if {k:v for k,v in prior.items() if k!='observed'}!=ack:raise ValueError('ack_identity_conflict')
 ack=prior
else:ack['observed']=time.time()
seal(root/'pg-ack.json',encoded(ack));print(json.dumps(ack))
'''

def publish(root,config,rebind=None,clock=None,reviews=(),validator=None):
 from contextlib import nullcontext
 def span(name):return clock.span(name) if clock else nullcontext()
 source=root;inp=json.loads((source/'input.json').read_bytes());native=source.parent
 # A successor publication never overwrites executed inference or a failed bundle.
 import hashlib
 if validator is None:raise ValueError('qualified_validator_overlay_required')
 selection={'publisher':pin(Path(__file__)),'validator':pin(Path(__file__).with_name('general_validation.py')),'validator_runtime':pin(validator),'binding':pin((rebind or source)/'binding.py'),'reviews':sorted(pin(p) for p in reviews)}
 root=source/'publications'/hashlib.sha256(encoded(selection)).hexdigest()
 helpers={'general_validation.py','rollout_io.py','rollout_contract.py'}
 executed=json.loads((source/'request.json').read_bytes())['files']
 for name in helpers:
  if name in executed and pin(Path(__file__).with_name(name))!=executed[name]:raise ValueError('executed_helper_requires_distinct_successor_name')
 for p in source.iterdir():
  if p.is_file() and p.name not in helpers|{'publication-manifest.json','server-receipt.json','publisher.py','projection_binding.py','published-projection.json','rebind-receipt.json'} and not p.name.startswith('telemetry-delivery'):seal(root/p.name,p.read_bytes())
 for path in reviews:seal(root/('review-'+pin(path)+'.json'),path.read_bytes())
 seal(root/'validator-runtime.json',validator.read_bytes())
 for p in inp['panels']:seal(root/f'frame-{p["frame_index"]:08d}.jpg',(native/p['sample']['file']).read_bytes())
 for name in ('general_validation.py','rollout_io.py','rollout_contract.py'):seal(root/name,Path(__file__).with_name(name).read_bytes())
 seal(root/'projection_binding.py',((rebind or source)/'binding.py').read_bytes())
 seal(root/'published-projection.json',((rebind or source)/'projection.json').read_bytes())
 if rebind:seal(root/'rebind-receipt.json',(rebind/'receipt.json').read_bytes())
 seal(root/'publisher.py',Path(__file__).read_bytes())
 from general_validation import validate
 with span('publication.validate_local'):validate(root)
 excluded={'publication-manifest.json','server-receipt.json'}
 files={p.name:p.read_bytes() for p in root.iterdir() if p.is_file() and p.name not in excluded and not p.name.startswith('telemetry-delivery')}
 manifest={'purpose':'finite generic rough enrichment layered on existing ingest and optional specialist evidence','files':{n:__import__('hashlib').sha256(v).hexdigest() for n,v in files.items()}}
 seal(root/'publication-manifest.json',encoded(manifest));sha=pin(root/'publication-manifest.json');items=[{'name':n,'sha256':manifest['files'][n],'data':base64.b64encode(v).decode()} for n,v in files.items()]
 with span('publication.transfer_and_host_fsync'):
  for start in range(0,len(items),8):remote('pumped-piglet',SAVE,{'digest':sha,'files':items[start:start+8]})
  staged=remote('pumped-piglet',SAVE,{'digest':sha,'manifest':manifest})
 # Use existing qualified context runtime for Pillow/jsonschema, with protected DB credentials supplied only server-side.
 import subprocess
 wrapper='import json,subprocess,sys;p=json.load(sys.stdin);r=subprocess.run([p["python"],"-c",p["code"]],input=json.dumps(p["packet"]),text=True,capture_output=True);sys.stdout.write(r.stdout);sys.stderr.write(r.stderr);sys.exit(r.returncode)'
 with span('publication.remote_validate_commit_readback'):
  try:ack=remote('pumped-piglet',wrapper,{'python':config['server_python'],'code':PUBLISH,'packet':{'root':staged['root'],'digest':sha,'server_script':config['server_script']}})
  except subprocess.CalledProcessError as exc:
   seal(root/f'remote-error-{time.time_ns()}.json',encoded({'exit':exc.returncode,'stdout':exc.stdout,'stderr':exc.stderr,'observed':time.time()}))
   raise RuntimeError('Remote publication failed: '+(exc.stderr or '').splitlines()[-1]) from exc
 seal(root/'server-receipt.json',encoded(ack));return {**ack,'local_publication':str(root)}

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--config',type=Path,required=True);p.add_argument('--rebind',type=Path);p.add_argument('--review',action='append',type=Path,default=[]);p.add_argument('--validator',required=True,type=Path);a=p.parse_args()
 import sqlite3
 from general_infer import GeneralTelemetry
 with sqlite3.connect(a.root/'telemetry/spans.sqlite3') as db:trace,span_id=db.execute("SELECT trace_id,id FROM spans WHERE name='pipeline.enrich' ORDER BY start_ns LIMIT 1").fetchone()
 clock=GeneralTelemetry(a.root/'publication-telemetry');failure=None
 try:
  with clock.span('publication',carrier={'traceparent':f'00-{trace}-{span_id}-01'}):print(json.dumps(publish(a.root,json.loads(a.config.read_bytes()),a.rebind,clock,a.review,a.validator),indent=2))
 except BaseException as exc:failure=type(exc).__name__;raise
 finally:seal(a.root/'publication-telemetry'/f'delivery-{time.time_ns()}.json',encoded({**clock.flush(),'operation_error':failure}))
