"""Freeze native ingest/face/action receipts and fetch existing frame bytes only."""
import argparse,base64,json,sys,time
from pathlib import Path
from rollout_io import pin,seal
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''
import json,pathlib,sys,time
p=json.load(sys.stdin);sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store as s
database,snapshot=s.native();jobs,stages=snapshot();job=next(j for j in jobs if j['asset']==p['asset'])
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 spec=s.source_spec(job,stages.get((job['asset'],job['source_version']),[]),'general-thin-slice-v1',db)
 faces=db.execute('SELECT evidence,receipt_sha256,observed FROM household_video_native_faces WHERE asset=%s AND source_version=%s ORDER BY face_id',(job['asset'],job['source_version'])).fetchall()
 frame_faces=db.execute('SELECT evidence,receipt_sha256,observed FROM household_video_native_face_frames WHERE asset=%s AND source_version=%s ORDER BY sample_id',(job['asset'],job['source_version'])).fetchall()
 action=db.execute('SELECT to_jsonb(r) FROM household_video_current_actions r WHERE asset=%s',(job['asset'],)).fetchall()
 rough=db.execute('SELECT run,model,window_id,result,receipt_sha256 FROM household_video_action_evaluation.model_results WHERE result->>\'asset\'=%s',(job['asset'],)).fetchall()
 reviewed=db.execute('SELECT to_jsonb(r) FROM household_video_action_evaluation.current_rough_visibility r WHERE asset=%s',(job['asset'],)).fetchall()
print(json.dumps({'observed':time.time(),'spec':spec,'faces':faces,'face_frames':frame_faces,'actions':[r[0] for r in action],'existing_specialist_results':{'evaluations':rough,'reviewed_current':[r[0] for r in reviewed]}}))
'''
FRAMES=r'''
import base64,hashlib,json,pathlib,sys
p=json.load(sys.stdin);out=[]
for sample in p['samples']:
 raw=pathlib.Path(sample['retained_path']).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=sample['sha256']:raise ValueError('retained_frame_changed')
 out.append({'file':sample['file'],'sha256':sample['sha256'],'bytes':base64.b64encode(raw).decode()})
print(json.dumps(out))
'''

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--inventory',type=Path,required=True);p.add_argument('--asset',required=True);a=p.parse_args()
 config=json.loads(a.config.read_bytes());old=next(x for x in json.loads(a.inventory.read_bytes())['rows'] if x['asset']==a.asset)
 data=remote('pumped-piglet',READ,{**config,'asset':a.asset})
 if old['source_version']!=data['spec']['source_version']:raise ValueError('selection_source_changed')
 data['previous_ingest']={'captions':old['captions'],'binding':'path_alias_and_size_only','inventory_sha256':pin(a.inventory)}
 root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/general-slice/inputs'/a.asset/str(time.time_ns())
 seal(root/'input.json',encoded(data))
 for start in range(0,len(data['spec']['samples']),20):
  for frame in remote('pumped-piglet',FRAMES,{'samples':data['spec']['samples'][start:start+20]}):seal(root/frame['file'],base64.b64decode(frame['bytes']))
 print(json.dumps({'root':str(root),'input_sha256':pin(root/'input.json'),'frames':len(data['spec']['samples']),'observations':len(data['spec']['observations']),'faces':len(data['faces']),'actions':[{k:type(v).__name__ for k,v in r.items()} for r in data['actions']],'sample_observation':data['spec']['observations'][:1]},indent=2))
