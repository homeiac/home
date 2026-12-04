"""Freeze additive saved context and final request; preserve earlier input packets."""
import argparse,json,shutil,time
from pathlib import Path
from general_contract import schema,PROMPT
from rollout_contract import encoded
from rollout_io import seal,pin

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('roots',nargs='+',type=Path);p.add_argument('--revision',default='generic-v2');a=p.parse_args()
 for source in a.roots:
  old=source/'generic-v1';inp=json.loads((old/'input.json').read_bytes());ctxpath=sorted(source.glob('context-*.json'))[-1];ctx=json.loads(ctxpath.read_bytes())
  if ctx['input_sha256']!=inp['native_input_sha256'] or ctx['asset']!=inp['asset']:raise ValueError('context_source')
  out=source/a.revision;out.mkdir(exist_ok=True);segments=[]
  for j,row in enumerate(ctx['saved_audio']):
   if row['audio_state']!='speech':continue
   for k,s in enumerate(json.loads(row['transcript'] or '[]')):
    segments.append({**s,'id':f'a{j}-s{k}','source_job':row['id'],'audio_hash':row['audio_hash'],'binding':'saved_transcript_path_alias_size_hint','speaker_track':None})
  inp.update(context=ctx,context_sha256=pin(ctxpath),audio_segments=segments,prior_input_sha256=pin(old/'input.json'))
  inp['reuse'].update(new_transcription_calls=0,saved_transcript_segments=len(segments))
  for img in inp['images']:seal(out/img['file'],(old/img['file']).read_bytes())
  seal(out/'context.json',ctxpath.read_bytes());seal(out/'native-input.json',(source/'input.json').read_bytes());seal(out/'prior-input.json',(old/'input.json').read_bytes())
  seal(out/'prepare.py',(old/'prepare.py').read_bytes());seal(out/'binding.py',Path(__file__).with_name('general_contract.py').read_bytes());seal(out/'input.json',encoded(inp));seal(out/'schema.json',encoded(schema()))
  context={k:inp[k] for k in ('asset','scopes','previous_ingest','coverage','audio_segments')};context['observations']=[{'frame':v['frame_index'],'tracks':[r['track'] for r in v['observations']]} for v in inp['panels']]
  context['background_context']={k:ctx.get(k) for k in ('saved_immich','saved_reconciliations','saved_luna_captions','user_context')}
  context['background_context_policy']='Use to interpret context, but keep supplied facts separate from visual/audio discoveries. A user-provided guide role is already retained; do not claim to discover it visually or inflate model confidence by treating copied context as independent evidence. Imported names are unlocalized, never automatic track identities.'
  seal(out/'prompt.txt',(PROMPT+'\nScope metadata: '+json.dumps(context,sort_keys=True)).encode())
  seal(out/'finalize.py',Path(__file__).read_bytes())
  print(json.dumps({'root':str(out),'input_sha256':pin(out/'input.json'),'context_sha256':pin(out/'context.json'),'segments':len(segments),'location':ctx['saved_locations'],'user_context':ctx['user_context']}))
