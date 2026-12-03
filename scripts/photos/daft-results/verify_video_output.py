"""Independently verify PostgreSQL frame rows against Piglet's retained evidence."""
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import remote

CODE=r'''import hashlib,json,pathlib,sqlite3,subprocess,sys,time
packet=json.load(sys.stdin)
base=pathlib.Path('/var/lib/household-video-daft')
command=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
 '--request-timeout=15s','-n','database','exec','-i','postgres-postgresql-0','--',
 'psql','-XqAt','-U','postgres','-d','photo_enrichment','-v','ON_ERROR_STOP=1']
sql="SELECT coalesce(json_agg(f),'[]') FROM household_video_daft.frames f;"
p=subprocess.run(command,input=sql,text=True,capture_output=True,timeout=25)
if p.returncode:raise RuntimeError('postgres_readback_unavailable')
rows=json.loads(p.stdout);receipts={};assets={};actual_frames={};expected_frames={}
for row in rows:
 path=pathlib.Path(row['frame_path'])
 if not path.resolve().is_relative_to(base/'keyframe-evidence'):raise ValueError('frame_scope')
 with path.open('rb') as stream:pin=hashlib.file_digest(stream,'sha256').hexdigest()
 if pin!=row['frame_digest']:raise ValueError('postgres_frame_digest_mismatch')
 receipt=path.parent/'receipt.json'
 raw=receipt.read_bytes();value=json.loads(raw)
 if hashlib.sha256(raw).hexdigest()!=row['receipt_sha256']:raise ValueError('receipt_digest_mismatch')
 if value['source_version']!=row['source_version'] or value['asset']!=row['asset']:raise ValueError('source_binding')
 if value['hardware_decode'] is not True or value['software_fallback'] is not False or not value['cuda_visible_devices']:
  raise ValueError('actual_gpu_execution_missing')
 if value['backend']!='cuda-nvdec' or value['model_calls']!=0 or row['native_accepted'] is not False:raise ValueError('misattributed_work')
 if value.get('producer_image')!=packet['gpu_image'] or not value.get('producer_pod_uid'):
  raise ValueError('producer_image_binding')
 metadata=json.loads(row['metadata'])
 if metadata.get('producer_image')!=value['producer_image'] or metadata.get('producer_pod_uid')!=value['producer_pod_uid']:
  raise ValueError('postgres_producer_binding')
 actual_frames.setdefault(row['receipt_sha256'],set()).add((row['pts'],row['frame_digest'],row['is_key_frame'],row['interval_sample']))
 expected_frames[row['receipt_sha256']]={(f['pts'],f['sha256'],f['is_key_frame'],f['interval_sample']) for f in value['frames']}
 receipts[row['receipt_sha256']]={'asset':row['asset'],'path':str(receipt),'frames':len(value['frames']),
  'decoded_frames':value['decoded_frames'],'keyframes':sum(f['is_key_frame'] for f in value['frames']),
  'executor':value['executor'],'ray_node_id':value['ray_node_id'],'cuda_visible_devices':value['cuda_visible_devices'],
  'producer_image':value['producer_image'],'producer_pod_uid':value['producer_pod_uid']}
 assets[row['asset']]=assets.get(row['asset'],0)+1
if actual_frames!=expected_frames:raise ValueError('postgres_receipt_incomplete')
result={'observed':time.time(),'postgres_table':'household_video_daft.frames','verified_pg_frames':len(rows),
 'assets':assets,'receipts':receipts,'native_completed_by_daft':0}
if not rows:raise ValueError('no_gpu_pg_frames')
directory=base/'verification';directory.mkdir(mode=0o700,exist_ok=True)
target=directory/('video-pg-'+str(time.time_ns())+'.json');target.write_text(json.dumps(result,sort_keys=True))
result['verification_receipt']=str(target)
print(json.dumps(result))'''

if __name__=='__main__':
    result=remote('pumped-piglet',CODE,{'gpu_image':json.loads((HERE/'image-pins.json').read_bytes())['cuda']})
    (HERE/'private/video-output-verified.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
