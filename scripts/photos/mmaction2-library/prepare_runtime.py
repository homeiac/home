"""Prepare an isolated additive runtime under Piglet systemd, without GPU inference."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

ROOT = '/var/lib/household-video/coordinator-v1/mmaction2-library'
BASE = '/tmp/household-action-runtime/d0f4f1723c5b4a46e8cbdce54c879be6168c65c3f5d496217aec26bf4adce636'
ARTIFACTS = '/var/lib/household-video/coordinator-v1/action-model-comparison/artifacts/fcb199c3e85eaa4badb30cdc4744739aa62281f73b066204b5f648e566e2f2cf'

INSTALL_WORKER = r'''import hashlib,json,pathlib,subprocess,sys,tarfile,urllib.request
p=json.load(sys.stdin);root=pathlib.Path(p['root']);root.mkdir(parents=True,exist_ok=True)
for name,code in p['files'].items():
 target=root/name
 if target.exists() and target.read_text()!=code:raise ValueError('immutable_runtime_changed')
 target.write_text(code)
base=pathlib.Path(p['base']);python=base/'venv/bin/python'
if not (root/'venv/bin/python').exists():subprocess.run([str(python),'-m','venv',str(root/'venv')],check=True)
site=next((root/'venv/lib').glob('python*/site-packages'))
# Read-only parent dependency reuse. Own installs cannot overwrite parent files.
parent=next((base/'venv/lib').glob('python*/site-packages'))
(site/'qualified-action-base.pth').write_text(str(parent)+'\n')
subprocess.run([str(root/'venv/bin/python'),'-m','pip','install','--no-deps','--disable-pip-version-check','-r',str(root/'requirements-extra.txt')],check=True)
artifacts=root/'artifacts';artifacts.mkdir(exist_ok=True)
urls={
 'yolo11n-pose.pt':'https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n-pose.pt',
 'yunet.onnx':'https://media.githubusercontent.com/media/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet/face_detection_yunet_2023mar.onnx',
 'yunet-LICENSE':'https://raw.githubusercontent.com/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet/LICENSE',
 'bytetrack.yaml':'https://raw.githubusercontent.com/ultralytics/ultralytics/v8.3.40/ultralytics/cfg/trackers/bytetrack.yaml',
 'ultralytics-LICENSE':'https://raw.githubusercontent.com/ultralytics/ultralytics/v8.3.40/LICENSE',
 'mmaction2-source.tar.gz':'https://codeload.github.com/open-mmlab/mmaction2/tar.gz/4d6c93474730cad2f25e51109adcf96824efc7a3',
}
files={}
for name,url in urls.items():
 path=artifacts/name
 if not path.exists():
  with urllib.request.urlopen(url,timeout=90) as response:path.with_suffix('.partial').write_bytes(response.read())
  path.with_suffix('.partial').replace(path)
 sha=hashlib.sha256(path.read_bytes()).hexdigest()
 if name=='mmaction2-source.tar.gz' and sha!='17950e6cad2762b93e8e21c42a887297c3c03a8f35a450534e626898134e872c':raise ValueError('mmaction_source_digest')
 files[name]={'url':url,'sha256':sha,'bytes':path.stat().st_size}
(artifacts/'extra-models.json').write_text(json.dumps({'files':files},sort_keys=True))
source=root/'upstream';source.mkdir(exist_ok=True)
with tarfile.open(artifacts/'mmaction2-source.tar.gz') as archive:archive.extractall(source,filter='data')
source=next(source.glob('mmaction2-*'))
(site/'mmaction-upstream.pth').write_text('import sys; sys.path.insert(0, '+repr(str(source))+')\n')
test="import torch,mmcv,ultralytics,scenedetect,cv2; from ultralytics.trackers.byte_tracker import BYTETracker; from mmaction.apis import init_recognizer; print('imports_qualified_no_model_calls')"
subprocess.run([str(root/'venv/bin/python'),'-c',test],check=True)
with (root/'installed.txt').open('w') as out:subprocess.run([str(root/'venv/bin/python'),'-m','pip','freeze'],stdout=out,check=True)
print(json.dumps({'root':str(root),'base_site':str(parent),'mmaction_source':str(source),'model_calls':0}),flush=True)
'''

HOST_RUNNER = r'''import json,pathlib,subprocess,sys,time
root=pathlib.Path(sys.argv[1]);p=json.loads((root/'packet.json').read_bytes())
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=20s','-n','claudecodeui']
pods=json.loads(subprocess.check_output(k+['get','pods','-o','json']))['items']
ready=[x for x in pods if x['metadata']['name'].startswith('household-video-daft-gpu-worker-') and x['status']['phase']=='Running' and any(c['type']=='Ready' and c['status']=='True' for c in x['status'].get('conditions',[]))]
if len(ready)!=1:raise ValueError('one_ready_gpu_worker_required')
pod=ready[0];target='/tmp/household-mmaction2/'+p['code_sha256'];identity={'pod':pod['metadata']['name'],'uid':pod['metadata']['uid'],'root':target,'node':pod['spec']['nodeName']}
(root/'identity.json').write_text(json.dumps(identity))
packet={'root':target,'base':p['base'],'files':p['files']}
with (root/'install.log').open('a') as log:
 result=subprocess.run(k+['exec','-i',identity['pod'],'-c','ray-worker','--','python','-c',p['worker']],input=json.dumps(packet),text=True,stdout=log,stderr=subprocess.STDOUT)
 if result.returncode==0:
  artifacts=pathlib.Path(p['artifacts']);tar=subprocess.Popen(['tar','-C',str(artifacts),'-cf','-','artifacts.json','configs','tools','ntu60.pth','ucf101.pth'],stdout=subprocess.PIPE)
  try:result=subprocess.run(k+['exec','-i',identity['pod'],'-c','ray-worker','--','tar','-xf','-','-C',target+'/artifacts'],stdin=tar.stdout,stdout=log,stderr=subprocess.STDOUT)
  finally:tar.stdout.close()
  if tar.wait()!=0:raise ValueError('artifact_copy')
 (root/'result.json').write_text(json.dumps({'exit':result.returncode,'identity':identity,'finished':time.time(),'code_sha256':p['code_sha256']}))
sys.exit(result.returncode)
'''

INSTALL_HOST = r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path(p['host_root'])/'runtime'/(str(time.time_ns())+'-'+p['code_sha256'][:12]);root.mkdir(parents=True)
(root/'packet.json').write_text(json.dumps(p));(root/'prepare.py').write_text(p['runner']);unit='household-mmaction-prepare-'+root.name
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Nice=10','--property=StandardOutput=append:'+str(root/'run.log'),'--property=StandardError=append:'+str(root/'run.log'),'/usr/bin/python3',str(root/'prepare.py'),str(root)],check=True)
print(json.dumps({'root':str(root),'unit':unit,'mac_required':False}))
'''

if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    files = {name: (here/name).read_text() for name in ('requirements-extra.txt',)}
    packet = {'host_root': ROOT, 'base': BASE, 'artifacts': ARTIFACTS, 'files': files,
              'worker': INSTALL_WORKER, 'runner': HOST_RUNNER}
    packet['code_sha256'] = hashlib.sha256(json.dumps(packet, sort_keys=True).encode()).hexdigest()
    result = remote('pumped-piglet', INSTALL_HOST, packet)
    Path('/private/tmp/mmaction2-evidence/runtime-start.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
