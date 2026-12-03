"""Read selected index implementation and bounded native process cost on Piglet."""
import hashlib
import json
from pathlib import Path
from start_handoff import remote

CODE = r'''import hashlib,json,pathlib,re,shlex,subprocess,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime'])
raw=subprocess.check_output(['systemctl','show','household-video-index','-p','ExecStart','-p','MainPID','-p','Nice','-p','CPUWeight','-p','IOWeight','-p','CPUQuotaPerSecUSec','-p','MemoryMax'],text=True)
unit=dict(x.split('=',1) for x in raw.splitlines());pid=unit['MainPID'];proc=pathlib.Path('/proc')/pid
environment=shlex.split(subprocess.check_output(['systemctl','show','household-video-index','-p','Environment','--value'],text=True))
roots=[pathlib.Path(p) for v in environment if v.startswith('PYTHONPATH=') for p in v.partition('=')[2].split(':')]
roots.append(pathlib.Path(next((v.partition('=')[2] for v in environment if v.startswith('VIDEO_INDEX_LIBRARY=')),str(s/'adopter-library'))))
paths=[pathlib.Path(re.search(r'(/[^ ;]+/indexer.py)',unit['ExecStart']).group(1))]
for root in roots:
 for name in ('cricket/acceptance_index.py','cricket/acceptance.py','cricket/index_owner.py','cricket/temporal_index.py','cricket/projection_cache.py'):
  p=root/name
  if p.is_file():paths.append(p)
files={str(p):{'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'source':p.read_text()} for p in paths}
def sample():
 return {'observed':time.time(),'stat':(proc/'stat').read_text(),'io':(proc/'io').read_text(),'wchan':(proc/'wchan').read_text(),'syscall':(proc/'syscall').read_text(),'status':(proc/'status').read_text()}
before=sample();time.sleep(2);after=sample()
progress=json.loads((runtime/'index-owner-progress.json').read_bytes())
head=runtime/'projection-current';target=head.resolve()
sizes={p.name:p.stat().st_size for p in target.iterdir() if p.is_file()}
log=subprocess.check_output(['journalctl','-u','household-video-index','-n','12','--no-pager','-o','cat'],text=True)
print(json.dumps({'unit':unit,'files':files,'before':before,'after':after,'progress':progress,'revision_sizes':sizes,'log':log}))
'''

if __name__ == '__main__':
    result=remote('pumped-piglet',CODE,{})
    root=Path('/private/tmp/video-index-cost');root.mkdir(exist_ok=True)
    for name,item in result.pop('files').items():
        path=root/Path(name).name
        if hashlib.sha256(item['source'].encode()).hexdigest()!=item['sha256']:raise ValueError('source_pin')
        path.write_text(item['source'])
    (root/'observation.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
