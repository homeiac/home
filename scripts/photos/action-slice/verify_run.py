"""Read back durable evaluation rows and original receipts; no model or media calls."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
READ=r'''import hashlib,json,os,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path(p['root']);base=pathlib.Path('/var/lib/household-video/coordinator-v1/action-slice')
if root.parent!=base/'runs':raise ValueError('run_scope')
evaluation=json.loads((root/'evaluation.json').read_bytes())
sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current');import psycopg
os.environ['PGSERVICEFILE']='/etc/photo-enrichment/pg_service.conf';os.environ['PGPASSFILE']='/etc/photo-enrichment/pgpass'
with psycopg.connect(service='photo_pipeline',connect_timeout=10) as db:
 db.execute('SET TRANSACTION READ ONLY')
 dataset=db.execute('SELECT manifest FROM household_video_action_evaluation.datasets WHERE digest=%s',(evaluation['dataset_sha256'],)).fetchone()[0]
 rows=db.execute('SELECT request_digest,result,receipt_sha256 FROM household_video_action_evaluation.predictions WHERE dataset_digest=%s',(evaluation['dataset_sha256'],)).fetchall();by_request={r[0]:r[1:] for r in rows}
 verified=0;raw_responses=0;gpu_residency=[];completed_responses=0
 for case in evaluation['cases']:
  f=pathlib.Path(case['receipt'])
  if f.parent!=base/'receipts':raise ValueError('receipt_scope')
  raw=f.read_bytes();receipt=json.loads(raw);pin=hashlib.sha256(raw).hexdigest()
  if pin!=case['receipt_sha256'] or by_request[receipt['request']['sha256']]!=(case['result'],pin):raise ValueError('pg_receipt_readback_mismatch')
  verified+=1
  if 'response' in receipt['raw']:
   raw_responses+=1;completed_responses+=int(receipt['raw']['response'].get('done',False))
   gpu_residency.extend(m.get('size_vram',0) for m in receipt['raw'].get('running',{}).get('models',[]) if m['digest']==evaluation['model_digest'])
 qualification=None
 if p.get('qualification_root'):
  qroot=pathlib.Path(p['qualification_root'])
  if qroot.parent!=base/'runs':raise ValueError('qualification_scope')
  qualification=json.loads((qroot/'qualification.json').read_bytes())
  stored=db.execute('SELECT report FROM household_video_action_evaluation.qualifications WHERE digest=%s',(qualification['sha256'],)).fetchone()
  if stored is None or stored[0]!=qualification or qualification['dataset_sha256']!=evaluation['dataset_sha256']:raise ValueError('qualification_pg_readback')
 native=db.execute('SELECT count(*) FROM household_video_index.partitions').fetchone()[0]
print(json.dumps({'evaluation':evaluation,'qualification':qualification,'raw_response_count':raw_responses,'complete_raw_responses':completed_responses,'gpu_residency_bytes':sorted(set(gpu_residency)),'verified_pg_receipts':verified,'dataset_cases':len(dataset['cases']),'native_index_partitions_observed':native,'source':json.loads((root/'source.json').read_bytes())}))'''
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--receipt',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--qualification-receipt',type=Path);args=parser.parse_args()
 packet=json.loads(args.receipt.read_bytes())
 if args.qualification_receipt:packet['qualification_root']=json.loads(args.qualification_receipt.read_bytes())['root']
 out=remote('pumped-piglet',READ,packet);args.output.write_text(json.dumps(out,indent=2))
 print(json.dumps({k:v for k,v in out.items() if k not in ('evaluation','source','qualification')}))
 print(json.dumps({k:v for k,v in out['evaluation'].items() if k!='cases'}))
