"""Fresh query-only final proof for an explicitly completed finite source set."""
import argparse,json,subprocess,sys,time
from pathlib import Path
from rollout_io import pin,seal
from rollout_contract import encoded

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('completion',type=Path);p.add_argument('--config',required=True,type=Path);a=p.parse_args();previous=json.loads(a.completion.read_bytes());rows=[]
 out=a.completion.parent.parent.parent/'final-readbacks'/str(time.time_ns())
 for index,item in enumerate(previous['items']):
  if item['status']!='verified':raise ValueError('incomplete_finite_plan')
  run=item['publication']['run'];result=subprocess.run([sys.executable,str(Path(__file__).with_name('query_general.py')),'--config',str(a.config),'--run',run],capture_output=True,text=True,timeout=60)
  seal(out/f'{index}.stdout',result.stdout.encode());seal(out/f'{index}.stderr',result.stderr.encode())
  if result.returncode:raise RuntimeError('fresh_query_failed')
  receipt=json.loads(result.stdout);query=json.loads(Path(receipt['path']).read_bytes());raw=query['result'];roles=[r for s in raw['scopes'] for actor in s['actors'] for r in actor['roles']]
  rows.append({'asset':item['asset'],'run':run,'projection_sha256':query['projection_sha256'],'query_path':receipt['path'],'query_sha256':receipt['sha256'],'source_current':query['source_current'],'scopes':len(raw['scopes']),'actor_entries':sum(len(s['actors']) for s in raw['scopes']),'role_claims':len(roles),'role_scores_usable':sum(r['usable_confidence'] is not None for r in roles),'rejected_roles':sum(r['status']=='rejected' for r in roles),'provided_context_roles':sum(r.get('support_status')=='provided_context_not_independent_discovery' for r in roles),'native_face_candidates':len(raw['native_face_links']),'review_annotations':len(query['review_annotations']),'review_files':query['review_files'],'specialist_preserved':raw['specialist_enrichment']==json.loads((Path(item['root'])/'input.json').read_bytes())['specialist_enrichment'],'canonical_credit':raw['canonical_credit'],'calibrated':raw['calibrated'],'scale':raw['scale']})
 result={'observed':time.time(),'completion_sha256':pin(a.completion),'query_code_sha256':pin(Path(__file__).with_name('query_general.py')),'items':rows,'videos_verified':len(rows),'video_and_chunk_sets':sum(r['scopes'] for r in rows),'new_inference_calls':0,'scale':False}
 seal(out/'outcome.json',encoded(result));print(json.dumps({'path':str(out/'outcome.json'),**result},indent=2))
