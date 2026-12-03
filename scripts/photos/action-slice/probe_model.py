"""Run one server-owned structured-output/GPU capability probe on installed Ollama."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

PROBE=r'''import json,urllib.request,time
base='http://ollama-lb.ollama.svc.cluster.local';model='qwen3:4b';pin='359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7'
def call(route,packet=None):
 request=urllib.request.Request(base+route,data=None if packet is None else json.dumps(packet).encode(),headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(request,timeout=120) as response:return json.load(response)
tags=call('/api/tags')['models'];actual=next(v for v in tags if v['name']==model)
if actual['digest']!=pin:raise ValueError('model_digest_changed')
schema={'type':'object','properties':{'label':{'type':'string','enum':['unknown']}},'required':['label'],'additionalProperties':False}
started=time.time();result=call('/api/chat',{'model':model,'stream':False,'think':False,'format':schema,'messages':[{'role':'user','content':'No observations are provided. Return the unknown label as JSON.'}],'options':{'temperature':0,'num_ctx':4096,'num_predict':64,'num_batch':32,'num_thread':2}})
if json.loads(result['message']['content'])!={'label':'unknown'}:raise ValueError('structured_probe_failed')
print(json.dumps({'purpose':'capability_probe_not_accuracy_test','started':started,'finished':time.time(),'model':model,'digest':pin,'output':result,'running':call('/api/ps')}))'''

RUNNER=r'''import json,pathlib,subprocess,sys
p=json.loads(pathlib.Path(sys.argv[1]).read_bytes());root=pathlib.Path(sys.argv[1]).parent
cmd=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=15s','-n','claudecodeui','exec','-i','deployment/household-video-daft-video-driver','-c','driver','--','python','-']
r=subprocess.run(cmd,input=p['probe'],capture_output=True,text=True)
(root/'stderr.log').write_text(r.stderr)
if r.returncode:raise RuntimeError('model_probe_failed:'+str(r.returncode))
v=json.loads(r.stdout);(root/'result.json').write_text(json.dumps(v,sort_keys=True));print(json.dumps(v),flush=True)'''

INSTALL=r'''import hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);pin=hashlib.sha256(json.dumps(p,sort_keys=True).encode()).hexdigest();root=pathlib.Path('/var/lib/household-video/coordinator-v1/action-slice-probes')/pin;root.mkdir(parents=True,exist_ok=True)
for name,raw in [('runner.py',p['runner']),('packet.json',json.dumps({'probe':p['probe']}))]:
 f=root/name
 if f.exists() and f.read_text()!=raw:raise ValueError('immutable_probe_changed')
 f.write_text(raw)
unit='household-video-action-probe-'+pin[:12]
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=StandardOutput=append:'+str(root/'run.log'),'--property=StandardError=append:'+str(root/'run.log'),'/usr/bin/python3',str(root/'runner.py'),str(root/'packet.json')],check=True)
print(json.dumps({'unit':unit,'root':str(root),'mac_required':False}))'''

if __name__=='__main__':
    result=remote('pumped-piglet',INSTALL,{'runner':RUNNER,'probe':PROBE})
    Path('/private/tmp/action-slice-model-probe-start.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
