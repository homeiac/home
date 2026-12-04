"""Fresh read-only query for a generic evaluation with current source fencing."""
import argparse,json,sys,time,subprocess
from pathlib import Path
from rollout_contract import encoded
from rollout_io import pin,seal
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r"""
import hashlib,json,pathlib,sys,time
p=json.load(sys.stdin);sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store as s
database,_=s.native()
def json_equal(left,right):
 if type(left) in (int,float) and type(right) in (int,float):return left==right
 if type(left) is not type(right):return False
 if isinstance(left,dict):return left.keys()==right.keys() and all(json_equal(left[k],right[k]) for k in left)
 if isinstance(left,list):return len(left)==len(right) and all(json_equal(x,y) for x,y in zip(left,right))
 return left==right
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 row=db.execute('''SELECT r.result,r.receipt_sha256,m.manifest,
   (n.source_version=r.result->>'source_sha256' AND b.binding_digest=r.result->>'binding_digest') current_source
   FROM household_video_action_evaluation.model_results r
   JOIN household_video_action_evaluation.model_runs m USING(run)
   LEFT JOIN household_video_index.partitions n ON n.asset=r.result->>'asset'
   LEFT JOIN household_video_index.provenance_data b ON b.asset=n.asset
   WHERE r.run=%s AND r.model='luna_generic_rough_v1' AND r.window_id='video-and-chunks' ''',(p['run'],)).fetchone()
 if not row:raise ValueError('run_missing')
 value,sha,meta,current=row
 # JSONB normalizes numeric representation (including negative zero/exponents).
 # Verify the immutable original bytes and compare their parsed value to PG.
 retained=(pathlib.Path(meta['host_root'])/'host-validated.json').read_bytes()
 if hashlib.sha256(retained).hexdigest()!=sha or not json_equal(json.loads(retained),value) or meta['projection_sha256']!=sha:raise ValueError('stored_digest')
 if current is not True:raise ValueError('source_no_longer_current')
 roles=[{'scope':scope['id'],'start':scope['start'],'end':scope['end'],'track':a['track'],'role':r['value'],'confidence':r['usable_confidence'],'support_status':r.get('support_status','model_candidate'),'binding_errors':r.get('binding_errors',[]),'basis':r['basis'],'frames':[e['frame_index'] for e in r['evidence']],'face_ids':[f['face_id'] for f in r['face_links']],'speaker_association':r['speaker_association']} for scope in value['scopes'] for a in scope['actors'] for r in a['roles']]
 import copy
 usable=copy.deepcopy(value)
 for annotation in meta.get('review_annotations',[]):
  scope=next(s for s in usable['scopes'] if s['id']==annotation['scope']);actor=next(a for a in scope['actors'] if a['track']==annotation['track']);claim=actor[annotation['field']]
  if claim['value']!=annotation['value']:raise ValueError('review_claim_binding')
  claim['usable_confidence']=None;claim['review_disposition']=annotation['disposition'];claim['review_reason']=annotation['reason']
 print(json.dumps({'observed':time.time(),'run':p['run'],'source_current':current,'projection_sha256':sha,'host_root':meta['host_root'],'scopes':len(value['scopes']),'roles':roles,'result':value,'usable_result':usable,'review_annotations':meta.get('review_annotations',[]),'review_files':meta.get('review_files',{})}))
"""

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',required=True,type=Path);p.add_argument('--run',required=True);a=p.parse_args()
 try:result=remote('pumped-piglet',READ,{**json.loads(a.config.read_bytes()),'run':a.run})
 except subprocess.CalledProcessError as exc:raise RuntimeError((exc.stderr or '').strip()[-1500:]) from None
 root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/general-slice/queries'/str(time.time_ns());seal(root/'readback.json',encoded(result))
 print(json.dumps({'path':str(root/'readback.json'),'sha256':pin(root/'readback.json'),'run':result['run'],'source_current':result['source_current'],'scopes':result['scopes'],'roles':result['roles'],'native_face_links':len(result['result']['native_face_links']),'context':{'user':result['result']['context']['user_context'],'saved_immich_places':[x['metadata'].get('place') for x in result['result']['context'].get('saved_immich',[])]}},indent=2))
