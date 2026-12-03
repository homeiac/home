"""Qualify full GPU decoding of an unresolved source, without publishing a clock."""
import argparse
import json
from pathlib import Path
import subprocess
from check_api import kubectl_command

PROBE=r'''import av,hashlib,json,os,socket,sys
from av.codec.hwaccel import HWAccel
from fractions import Fraction
p=json.load(sys.stdin);source=p['source']
with open(source,'rb') as stream:
 if hashlib.file_digest(stream,'sha256').hexdigest()!=p['sha256']:raise ValueError('source_changed')
accel=HWAccel(device_type='cuda',device='0',allow_software_fallback=False)
with av.open(source,options={'fflags':'+genpts'},hwaccel=accel) as container:
 stream=container.streams.video[0];rows=[]
 for frame in container.decode(stream):
  if stream.codec_context.is_hwaccel is not True:raise ValueError('software_decode_forbidden')
  rows.append({'pts':frame.pts,'time_base':str(frame.time_base),'duration':frame.duration})
 print(json.dumps({'executor':socket.gethostname(),'cuda_visible_devices':os.environ.get('CUDA_VISIBLE_DEVICES'),'hardware_decode':stream.codec_context.is_hwaccel,'codec':stream.codec_context.name,'av':av.__version__,'frames':rows,'source_sha256':p['sha256'],'source_changed':False}))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('clock_receipt',type=Path);args=parser.parse_args()
    qualification=json.loads(args.clock_receipt.read_bytes());source=json.loads(qualification['source_version'])[0]
    command=kubectl_command()+['--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s','-n','claudecodeui']
    pods=json.loads(subprocess.check_output(command+['get','pods','-l','app.kubernetes.io/instance=household-video-daft,app.kubernetes.io/component=gpu-worker','-o','json']))['items']
    ready=[pod for pod in pods if not pod['metadata'].get('deletionTimestamp')
           and pod['status'].get('phase')=='Running' and pod['status'].get('containerStatuses')
           and all(c['ready'] for c in pod['status']['containerStatuses'])]
    if not ready:raise SystemExit('No ready NVIDIA worker; no decode attempted')
    pod=max(ready,key=lambda pod:pod['metadata']['creationTimestamp'])
    result=subprocess.run(command+['exec','-i',pod['metadata']['name'],'-c','ray-worker','--','python','-c',PROBE],input=json.dumps({'source':source,'sha256':qualification['source_sha256']}),text=True,capture_output=True,timeout=60)
    path=Path('/private/tmp/video-gpu-clock-'+qualification['asset']+'.json')
    if result.returncode:
        path.write_text(json.dumps({'exit':result.returncode,'stderr':result.stderr,'stdout':result.stdout}));raise SystemExit(result.stderr[-4000:])
    value=json.loads(result.stdout);value.update(asset=qualification['asset'],producer_pod_uid=pod['metadata']['uid'],producer_image=pod['spec']['containers'][0]['image'])
    path.write_text(json.dumps(value,indent=2));frames=value.pop('frames')
    print(json.dumps(value|{'decoded_frames':len(frames),'first':frames[:1],'last':frames[-1:],'missing_pts':sum(f['pts'] is None for f in frames),'receipt':str(path)}))
