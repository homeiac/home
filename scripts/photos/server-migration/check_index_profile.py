"""Read the finite private index timing probe and filesystem clone capability."""
import json
from pathlib import Path
from start_handoff import remote
CODE=r'''import json,pathlib,subprocess,sys,tempfile,time
p=json.load(sys.stdin);out={'observed':time.time(),'unit':subprocess.check_output(['systemctl','show',p['unit'],'-p','ActiveState','-p','MainPID','-p','ExecMainStatus'],text=True),'log':pathlib.Path(p['log']).read_text()[-12000:]}
pid=dict(x.split('=',1) for x in out['unit'].splitlines())['MainPID']
if pid!='0':
 proc=pathlib.Path('/proc')/pid
 out['process']={'wchan':(proc/'wchan').read_text(),'io':(proc/'io').read_text(),'fds':[str(x.resolve()) for x in (proc/'fd').iterdir() if 'index-cost' in str(x.resolve())]}
s=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime']);source=(runtime/'projection-current'/'temporal.sqlite3').resolve()
with tempfile.TemporaryDirectory(prefix='.index-clone-probe-',dir=source.parent.parent) as folder:
 start=time.perf_counter();r=subprocess.run(['cp','--reflink=always',str(source),folder+'/copy.sqlite3'],capture_output=True,text=True)
 out['clone']={'exit':r.returncode,'stderr':r.stderr,'seconds':time.perf_counter()-start,'bytes':source.stat().st_size}
print(json.dumps(out))'''
if __name__=='__main__':
    result=remote('pumped-piglet',CODE,json.loads(Path('/private/tmp/video-index-profile-start.json').read_bytes()))
    Path('/private/tmp/video-index-profile-result.json').write_text(json.dumps(result));print(json.dumps(result))
