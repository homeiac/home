"""Prepare an isolated Daft runtime in the existing Piglet subscription pod.

Does not change the old agent, read authentication contents, or submit a model
request. Its existing ChatGPT sign-in and SSH wrapper stay in their current home.
"""
import argparse
import json
from pathlib import Path
import subprocess
import time
from rollout_io import seal
from enrichment_repository import encoded

PREPARE=r'''
import hashlib,json,os,pathlib,subprocess,sys,time
root=pathlib.Path('/state/rough-general/runtime/daft-0.7.26-otel-1.45.2')
root.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,MISE_DATA_DIR='/state/mise',MISE_CONFIG_FILE='/config/mise.toml')
python=root/'venv/bin/python'
if not python.exists():
 subprocess.run(['/state/bin/mise','exec','python@3.11.15','--','python','-m','venv',str(root/'venv')],env=env,check=True)
requirements='daft==0.7.26\nopentelemetry-sdk==1.45.2\nopentelemetry-exporter-otlp-proto-http==1.45.2\n'
req=root/'requirements.txt'
if req.exists() and req.read_text()!=requirements:raise ValueError('runtime_requirements_changed')
req.write_text(requirements)
if not (root/'ready.json').exists():
 subprocess.run([str(python),'-m','pip','install','--only-binary=:all:','--report',str(root/'install-report.json'),'-r',str(req)],check=True,stdout=sys.stderr)
 subprocess.run([str(python),'-m','pip','check'],check=True,stdout=sys.stderr)
 frozen=subprocess.check_output([str(python),'-m','pip','freeze'],text=True)
 (root/'installed.txt').write_text(frozen)
 probe=subprocess.check_output([str(python),'-c','import daft; from opentelemetry.sdk.trace import TracerProvider; print(daft.__version__); print(daft.from_pylist([{"x":2}]).to_arrow().num_rows)'],text=True)
 value={'root':str(root),'python':str(python),'probe':probe,'observed':time.time(),
        'requirements_sha256':hashlib.sha256(req.read_bytes()).hexdigest(),
        'installed_sha256':hashlib.sha256((root/'installed.txt').read_bytes()).hexdigest(),
        'new_model_calls':0,'credentials_copied':False}
 (root/'ready.json').write_text(json.dumps(value,sort_keys=True))
print((root/'ready.json').read_text())
'''

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    cmd=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig')]
    pods=json.loads(subprocess.check_output(cmd+['get','pods','-n','claudecodeui','-l','app=video-codex-agent','-o','json'],text=True))['items']
    eligible=[p for p in pods if p['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu' and p['status']['phase']=='Running']
    if len(eligible)!=1:raise ValueError('one_existing_piglet_pod_required')
    pod=eligible[0]
    result=subprocess.run(cmd+['exec','-i','-n','claudecodeui',pod['metadata']['name'],'-c','implementer','--','python3','-c',PREPARE],capture_output=True,text=True,timeout=600)
    seal(args.output/'execution.json',encoded({'exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr,
        'pod':pod['metadata']['name'],'pod_uid':pod['metadata']['uid'],'node':pod['spec']['nodeName']}))
    if result.returncode:raise RuntimeError('worker_runtime_prepare_failed_see_receipt')
    ready=json.loads(result.stdout);seal(args.output/'ready.json',encoded(ready));print(json.dumps(ready))

if __name__=='__main__':main()
