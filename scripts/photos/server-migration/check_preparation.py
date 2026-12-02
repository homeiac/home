"""Inspect bounded current preparation metadata, without reading originals."""
import json
from pathlib import Path
import subprocess
from start_handoff import ssh

CODE=r'''import collections,json,pathlib,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime']);out={'observed':time.time()}
path=runtime/'stage-feeder/preparation-pool.json';state=json.loads(path.read_bytes());jobs=state.get('jobs',[]);out['job_shape']=type(jobs).__name__
if isinstance(jobs,dict):jobs=list(jobs.values())
out['job_states']=dict(collections.Counter(str(j.get('state',j.get('status'))) for j in jobs))
out['job_fields']=list(jobs[0]) if jobs else []
rows=[]
for job in jobs:
 if job.get('state') not in ('running','cleanup_pending'):continue
 root=pathlib.Path(job['root']);p=root/'progress.json';v=json.loads(p.read_bytes()) if p.exists() else {}
 rows.append({'asset':job.get('asset'),'state':job.get('state'),'phase':v.get('phase'),'observed':v.get('observed'),'error':v.get('error'),'source_offset':v.get('source_offset'),'target_bytes':v.get('target_bytes')})
 if len(rows)>=64:break
out['children']=rows;print(json.dumps(out))
'''
r=subprocess.run(ssh('pumped-piglet')+['python3 -'],input=CODE,text=True,capture_output=True,timeout=20)
if r.returncode:raise RuntimeError(r.stderr)
Path('/private/tmp/video-piglet-preparation.json').write_text(r.stdout);print(r.stdout)
