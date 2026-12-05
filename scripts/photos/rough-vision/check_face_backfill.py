"""Read aggregate face worker status and saved Prometheus data without enqueueing."""
import json

from query_video_example import remote

READ = r'''
import json,pathlib,subprocess
unit='household-video-face-backfill.service'
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/library')
metrics=pathlib.Path('/var/lib/prometheus/node-exporter/video_face_backfill.prom')
status=subprocess.check_output(['systemctl','show',unit,'-p','ActiveState,SubState,Result,NRestarts,ExecMainStatus,MainPID'],text=True)
from collections import Counter
import os
runtime=subprocess.run(['/var/lib/household-video-daft/venv/bin/python','-c',
 'import opentelemetry.sdk.trace; import opentelemetry.exporter.otlp.proto.http.trace_exporter'],
 capture_output=True,env={**os.environ,'PYTHONPATH':str(root.parent/'face-otel-1.45.2')}).returncode==0
backfill=root/'face-backfill'
held=Counter()
for path in (backfill/'held').glob('*'):
 try:held[json.loads(path.read_text())['state']]+=1
 except (OSError,ValueError,KeyError):pass
latest=[]
for path in sorted((backfill/'runs').glob('*/*/*/*'),key=lambda path:path.stat().st_mtime,reverse=True)[:3]:
 entry={}
 for name in ('result','progress','error','trace','trace-delivery'):
  try:value=json.loads((path/(name+'.json')).read_text())
  except (OSError,ValueError):continue
  entry[name]={key:value[key] for key in ('error','frames','pending','faces','selected_frames',
                                         'verified_faces','native_complete','complete','observed','trace_id',
                                         'collector_acknowledged','errors') if key in value}
  if name=='progress' and value.get('recognition'):
   entry[name]['recognition_jobs']=dict(Counter(value['recognition']['jobs'].values()))
 latest.append(entry)
journal=subprocess.check_output(['journalctl','-u',unit,'-n','6','--no-pager','-o','short-iso'],text=True)
print(json.dumps({'service':status,'metrics':metrics.read_text() if metrics.exists() else None,'otel_host_runtime':runtime,'held_reasons':held,'recent_batches':latest,'journal':journal}))
'''

if __name__ == '__main__':
    print(json.dumps(remote('pumped-piglet', READ, {}), indent=2))
