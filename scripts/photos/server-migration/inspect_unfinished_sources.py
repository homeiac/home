"""Read exact remaining source-stage references and preparation ownership metadata."""
import argparse
import json
from pathlib import Path
import uuid
from start_handoff import remote

READ=r'''import hashlib,json,pathlib,sqlite3,subprocess,sys,time
packet=json.load(sys.stdin);assets=packet['assets'];s=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime'])
pool=json.loads((runtime/'stage-feeder/preparation-pool.json').read_bytes()).get('jobs',{})
cfg=json.loads((s/'provider-config.json').read_bytes());owner=json.loads(pathlib.Path(cfg['owner']['path']).read_bytes());native=json.loads(pathlib.Path(owner['config']).read_bytes())
parent_root=pathlib.Path(native['parent_root'])
out={'observed':time.time(),'sources':[]}
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 db.row_factory=sqlite3.Row
 for asset in assets:
  row={'asset':asset,'job':dict(db.execute('SELECT * FROM jobs WHERE asset=?',(asset,)).fetchone()),
   'stages':[dict(r) for r in db.execute('SELECT * FROM temporal_stages WHERE asset=?',(asset,))],
   'preparation':[j for j in pool.values() if j.get('asset')==asset]}
  row['enrollments']=[]
  for path in parent_root.glob('*/intent.json'):
   intent=json.loads(path.read_bytes())
   if intent.get('asset')!=asset:continue
   item={'folder':str(path.parent),'intent':intent,'enrolled':(path.parent/'enrolled.json').exists(),'invocations':[]}
   selected=path.parent/'invocations/selected.json'
   if selected.exists():
    selection=json.loads(selected.read_bytes());folder=selected.parent/selection['id']
    for name in ('registration.json','parent.json','claim-intent.json'):
     candidate=folder/name
     if candidate.exists():item['invocations'].append({'name':name,'value':json.loads(candidate.read_bytes())})
   row['enrollments'].append(item)
  for stage in row['stages']:
   if stage['stage']!='source':continue
   path=pathlib.Path(stage['reference']);raw=path.read_bytes()
   if hashlib.sha256(raw).hexdigest()!=stage['digest']:raise ValueError('source_receipt_changed')
   proof=json.loads(raw);stage['source_proof']={k:proof[k] for k in ('asset','source','archive_reference','source_sha256','source_version','native_source_version') if k in proof}
   source=pathlib.Path(proof.get('source') or proof.get('archive_reference',''))
   with source.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
   if actual!=proof['source_sha256']:raise ValueError('retained_source_changed')
   result=subprocess.run([native['ffprobe']['path'],'-v','error','-show_streams','-show_format','-of','json',str(source)],text=True,capture_output=True,timeout=20)
   stage['probe_exit']=result.returncode
   if result.returncode==0:
    value=json.loads(result.stdout);keys=('codec_name','codec_type','width','height','start_pts','duration_ts','time_base','sample_aspect_ratio','nb_frames','avg_frame_rate','r_frame_rate','duration','start_time')
    stage['streams']=[{k:v[k] for k in keys if k in v} for v in value['streams']]
    stage['format']={k:v for k,v in value['format'].items() if k in ('format_name','duration','start_time','size','probe_score')}
   if packet.get('decode_clock'):
    frames=subprocess.run([native['ffprobe']['path'],'-v','error',*(['-fflags','+genpts'] if packet.get('genpts') else []),'-select_streams','v:0','-show_frames',
     '-show_entries','frame=pts,best_effort_timestamp,pkt_dts,duration,pkt_duration,key_frame','-of','json',str(source)],text=True,capture_output=True,timeout=20)
    stage['decoded_clock']={'exit':frames.returncode,'stderr':frames.stderr,'genpts':bool(packet.get('genpts')),'frames':json.loads(frames.stdout).get('frames',[]) if frames.returncode==0 else []}
  out['sources'].append(row)
print(json.dumps(out))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('assets',nargs='+',type=lambda v:str(uuid.UUID(v)));parser.add_argument('--decode-clock',action='store_true');parser.add_argument('--genpts',action='store_true');args=parser.parse_args()
    result=remote('pumped-piglet',READ,{'assets':args.assets,'decode_clock':args.decode_clock,'genpts':args.genpts})
    Path('/private/tmp/video-unfinished-sources.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
