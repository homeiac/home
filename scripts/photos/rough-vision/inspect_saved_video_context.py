"""Read existing GPS enrichment, captions and ASR; never infer or mutate state."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from uuid import UUID
from query_video_example import BOOT,remote

READ=BOOT+r'''
import pathlib,sqlite3
from source_inputs import native_snapshot
jobs,_=native_snapshot();out=[]
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 for asset in p['assets']:
  job=next(j for j in jobs if j['asset']==asset)
  path,_,size,*_=json.loads(job['source_version']);suffix=path.removeprefix('/external/gphotos/')
  item={'asset':asset,'source_version':job['source_version'],'binding':'path_or_alias_and_size_hint','saved_audio':[],'media_metadata':[],'gps_enrichment':[]}
  item['media_metadata']=[dict(zip(('path','latitude','longitude','gps_source'),r)) for r in db.execute("SELECT path,to_jsonb(m)->'latitude',to_jsonb(m)->'longitude',to_jsonb(m)->'gps_source' FROM enriched_media m WHERE size_bytes=%s AND (path=%s OR right(path,length(%s)+1)='/'||%s)",(size,suffix,suffix,suffix)).fetchall()]
  item['gps_enrichment']=[dict(zip(('path','status','summary','context','input','model'),r)) for r in db.execute("SELECT path,status,summary,context,input,model FROM photo_context WHERE size_bytes=%s AND (path=%s OR right(path,length(%s)+1)='/'||%s)",(size,suffix,suffix,suffix)).fetchall()]
  ledger=pathlib.Path('/local-3TB-backup/photo-enrichment/audio-story/ledger.sqlite3')
  with sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True) as saved:
   saved.row_factory=sqlite3.Row;saved.execute('PRAGMA query_only=ON')
   for r in saved.execute('SELECT id,path,aliases,visual_summary,audio_state,transcript,audio_hash,language FROM jobs WHERE size_bytes=?',(size,)):
    value=dict(r);paths=[value['path'],*json.loads(value['aliases'] or '[]')]
    if any(q==suffix or q.endswith('/'+suffix) for q in paths):item['saved_audio'].append(value)
  out.append(item)
 print(json.dumps(out,default=str))
'''

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset',action='append',required=True,type=lambda v:str(UUID(v)))
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    try:
        result=remote('pumped-piglet',READ,{'assets':args.asset})
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'Remote read failed').strip()) from None
    if args.output:
        os.umask(0o077);args.output.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        args.output.write_text(json.dumps(result,indent=2));args.output.chmod(0o600)
    print(json.dumps([{'asset':r['asset'],'captions':[a['visual_summary'] for a in r['saved_audio']],
        'audio_states':[a['audio_state'] for a in r['saved_audio']],
        'gps':r['media_metadata'],'enrichment':[{'status':e['status'],'summary':e['summary']} for e in r['gps_enrichment']]} for r in result],indent=2))
