"""Probe retained source metadata on Piglet and exact failed remote unit logs."""
import json
from pathlib import Path
from start_handoff import remote

CODE=r'''import hashlib,json,pathlib,subprocess,sys
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Transport,Target
from photo_geometry.local_transport import configure
configure(Transport,Target)
state=json.loads((pathlib.Path(cfg['root'])/'schedule/scheduler.json').read_bytes());out=[]
for parent in state['parents']:
 held=[c for c in parent['children'] if c.get('hold') and c['state']!='released']
 if not held:continue
 source=parent['enrollment']['source'];decoder='/var/tmp/household-video-decoder-1baa4ab43583a6c9/ffprobe'
 meta=subprocess.run([decoder,'-v','error','-select_streams','v:0','-show_entries','stream=width,height,sample_aspect_ratio,display_aspect_ratio,codec_name:stream_side_data','-of','json',source],capture_output=True,text=True,timeout=30)
 row={'parent':parent['enrollment_id'],'metadata':json.loads(meta.stdout) if meta.returncode==0 else {'error':meta.stderr},'failures':[]}
 for c in held[:1]:
  rt=json.loads(pathlib.Path(cfg['backends'][c['backend']]['runtime']['path']).read_bytes());t=Transport(Target(rt['target']),pathlib.Path(cfg['inventory']),run_id=c['operation_id'])
  _,raw=t.execute(['journalctl','--no-pager','-n','25','-o','cat','-u','evidence-job-'+c['operation_id']],timeout=20)
  row['failures'].append({'backend':c['backend'],'run_id':c['operation_id'],'log':raw.decode() if isinstance(raw,bytes) else raw})
 out.append(row)
print(json.dumps(out))
'''
if __name__=='__main__':
    result=remote('pumped-piglet',CODE,{})
    Path('/private/tmp/video-blocked-geometry.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
