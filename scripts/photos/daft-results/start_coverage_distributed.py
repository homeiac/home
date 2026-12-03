"""Run the finite Daft proof under a Piglet-owned systemd unit, not the Mac."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote

RUNNER = r'''import hashlib,json,pathlib,re,subprocess,sys,time
p=json.loads(pathlib.Path(sys.argv[1]).read_bytes());root=pathlib.Path('/var/lib/household-video/coordinator-v1/evidence-coverage')
while not (root/'current.json').is_file() or json.loads((root/'current.json').read_bytes()).get('version',0)<5:time.sleep(2)
command=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=15s','-n','claudecodeui','exec','-i','deployment/household-video-daft-video-driver','-c','driver','--','python','-']
r=subprocess.run(command,input=p['source'],capture_output=True,text=True)
folder=root/'daft-checks';folder.mkdir(exist_ok=True)
if r.returncode:
 detail=re.sub(r'postgres(?:ql)?://[^\s]+','<database connection>',r.stderr[-2000:])
 raise RuntimeError('coverage_daft_failed:'+detail)
lines=[line.split('=',1)[1] for line in r.stdout.splitlines() if line.startswith('COVERAGE_DAFT_RESULT=')]
if len(lines)!=1:raise ValueError('coverage_daft_result_missing')
v=json.loads(lines[0]);v['source_sha256']=hashlib.sha256(p['source'].encode()).hexdigest()
name=str(time.time_ns())+'.json';raw=json.dumps(v,sort_keys=True);(folder/name).write_text(raw)
print(json.dumps({'receipt':str(folder/name),**v}),flush=True)
'''

INSTALL = r'''import hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);pin=hashlib.sha256((p['runner']+p['source']).encode()).hexdigest()
root=pathlib.Path('/var/lib/household-video/coordinator-v1/coverage-proof-releases')/pin;root.mkdir(parents=True,exist_ok=True)
for name,raw in [('run.py',p['runner']),('packet.json',json.dumps({'source':p['source']}))]:
 path=root/name
 if path.exists() and path.read_text()!=raw:raise ValueError('immutable_proof_changed')
 path.write_text(raw)
unit='household-video-coverage-daft-'+pin[:12]+'-'+str(time.time_ns())
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=StandardOutput=append:'+str(root/'proof.log'),'--property=StandardError=append:'+str(root/'proof.log'),'/usr/bin/python3',str(root/'run.py'),str(root/'packet.json')],check=True)
print(json.dumps({'unit':unit,'log':str(root/'proof.log'),'mac_required':False}))'''

if __name__ == '__main__':
    source = Path(__file__).with_name('coverage_distributed.py').read_text()
    result = remote('pumped-piglet', INSTALL, {'source': source, 'runner': RUNNER})
    Path('/private/tmp/video-coverage-daft-start.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
