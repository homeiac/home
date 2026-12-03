"""Compare a retained unresolved stream with generated PTS and native FFmpeg sampling.

Read-only: never enroll, release claims, reencode sources or publish inferred clocks.
Full decoder timestamps stay in a private receipt; stdout contains the comparison.
"""
import argparse
import json
import subprocess
from pathlib import Path
import uuid

READ=r'''import hashlib,json,pathlib,re,sqlite3,subprocess,sys,time
from fractions import Fraction
p=json.load(sys.stdin);asset=p['asset'];state=pathlib.Path('/var/lib/household-video/coordinator-v1')
cfg=json.loads((state/'provider-config.json').read_bytes());owner=json.loads(pathlib.Path(cfg['owner']['path']).read_bytes());native=json.loads(pathlib.Path(owner['config']).read_bytes())
runtime=pathlib.Path(json.loads((state/'relocation/source-closed.json').read_bytes())['runtime'])
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 stage=db.execute("SELECT reference,digest FROM temporal_stages WHERE asset=? AND stage='source'",(asset,)).fetchone()
 version=db.execute('SELECT source_version FROM jobs WHERE asset=?',(asset,)).fetchone()[0]
raw=pathlib.Path(stage[0]).read_bytes()
if hashlib.sha256(raw).hexdigest()!=stage[1]:raise ValueError('source_checkpoint_changed')
proof=json.loads(raw);source=pathlib.Path(proof.get('source') or proof['archive_reference'])
with source.open('rb') as stream:pin=hashlib.file_digest(stream,'sha256').hexdigest()
if pin!=proof['source_sha256']:raise ValueError('source_changed')
probe=native['ffprobe']['path'];ffmpeg=str(pathlib.Path(probe).with_name('ffmpeg'))
def probe_json(arguments):
 result=subprocess.run([probe,'-v','error','-threads','1',*arguments,'-of','json',str(source)],text=True,capture_output=True,timeout=20)
 if result.returncode or result.stderr.strip():raise ValueError('decoder_errors_prevent_clock_qualification')
 return json.loads(result.stdout)
metadata=probe_json(['-select_streams','v:0','-show_streams'])['streams'][0]
frames=probe_json(['-fflags','+genpts','-select_streams','v:0','-show_frames','-show_entries','frame=pts,duration,pkt_duration'])['frames']
tb=Fraction(metadata['time_base']);origin=int(metadata['start_pts']);end=origin
previous=None
for frame in frames:
 pts=frame['pts'];duration=int(frame.get('duration',frame.get('pkt_duration',0)))
 if type(pts)!=int or duration<=0 or (previous is not None and pts<=previous):raise ValueError('unresolved_or_nonmonotonic_decoded_clock')
 previous=pts;end=max(end,pts+duration)
duration=(end-origin)*tb
if not frames or duration<=0:raise ValueError('empty_decoded_clock')
n=-(-duration//15);bounds=[Fraction(-(-i*duration//n)) for i in range(n)]+[duration]
comparisons=[]
for start,stop in zip(bounds,bounds[1:]):
 absolute_start=float(origin*tb+start);absolute_end=float(origin*tb+stop)
 selection=f"select='gte(t,{absolute_start})*lt(t,{absolute_end})*if(isnan(prev_selected_t),1,gte(t-prev_selected_t,{1/8}))',showinfo"
 args=[ffmpeg,'-hide_banner','-nostdin','-loglevel','info','-threads','1','-filter_threads','1','-noautorotate','-ss',str(float(start)),'-t',str(float(stop-start)),'-copyts','-i',str(source),'-an','-map','0:v:0','-vf',selection,'-fps_mode','passthrough','-threads','1','-f','rawvideo','-pix_fmt','bgr24','pipe:1']
 result=subprocess.run(args,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True,timeout=20)
 bases=re.findall(r'config in time_base:\s*(\d+/\d+)',result.stderr)
 pts=[int(v) for v in re.findall(r'\bn:\s*\d+\s+pts:\s*(-?\d+)',result.stderr)]
 expected=[];last=None
 for frame in frames:
  when=frame['pts']*tb
  if float(when)<absolute_start or float(when)>=absolute_end:continue
  if last is None or when-last>=Fraction(1,8):expected.append(str(when));last=when
 actual=[str(v*Fraction(bases[-1])) for v in pts] if bases else []
 comparisons.append({'interval':[str(start),str(stop)],'exit':result.returncode,'expected_times':expected,'actual_times':actual,'matches':result.returncode==0 and bool(expected) and actual==expected,'log_tail':result.stderr[-2000:]})
out={'observed':time.time(),'asset':asset,'source_version':version,'source_sha256':pin,'ffprobe_sha256':hashlib.file_digest(open(probe,'rb'),'sha256').hexdigest(),'ffmpeg_sha256':hashlib.file_digest(open(ffmpeg,'rb'),'sha256').hexdigest(),'metadata_clock':{k:metadata.get(k) for k in ('start_pts','duration_ts','time_base')},'candidate_clock':{'origin_pts':origin,'time_base':str(tb),'duration':str(duration),'basis':'ffprobe_genpts_complete_decode_to_eof','decoded_frames':len(frames),'first_pts':frames[0]['pts'],'end_pts_exclusive':end},'comparisons':comparisons,'native_sampling_equivalent':all(row['matches'] for row in comparisons),'canonical_mutations':0}
print(json.dumps(out))'''

if __name__=='__main__':
    from start_handoff import remote
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('asset',type=lambda value:str(uuid.UUID(value)));args=parser.parse_args()
    try:result=remote('pumped-piglet',READ,{'asset':args.asset})
    except subprocess.CalledProcessError as error:raise SystemExit(error.stderr[-3000:]) from None
    path=Path('/private/tmp/video-source-clock-'+args.asset+'.json');path.write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='comparisons'}|{'receipt':str(path),'intervals':[{'interval':r['interval'],'exit':r['exit'],'matches':r['matches'],'expected_samples':len(r['expected_times']),'actual_samples':len(r['actual_times'])} for r in result['comparisons']]}))
