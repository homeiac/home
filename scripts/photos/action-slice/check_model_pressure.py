"""Native USE/error readback; generic perf orchestrator has no K8s implementation."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''import concurrent.futures,json,subprocess
base=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=10s']
queries={'pods':['-n','ollama','get','pods','-l','app=ollama-gpu','-o','json'],
 'usage':['top','pods','-n','ollama','--containers'],
 'gpu':['-n','ollama','exec','deployment/ollama-gpu','-c','ollama','--','nvidia-smi','--query-gpu=name,memory.total,memory.used,utilization.gpu,utilization.memory','--format=csv,noheader'],
 'models':['-n','ollama','exec','deployment/ollama-gpu','-c','ollama','--','ollama','ps'],
 'pressure':['-n','ollama','exec','deployment/ollama-gpu','-c','ollama','--','sh','-c','cat /proc/pressure/cpu /proc/pressure/memory /proc/pressure/io /sys/fs/cgroup/memory.events /sys/fs/cgroup/cpu.stat'],
 'logs':['-n','ollama','logs','deployment/ollama-gpu','-c','ollama','--since=8m','--tail=100']}
def call(item):
 k,args=item;r=subprocess.run(base+args,capture_output=True,text=True,timeout=16);return k,{'exit':r.returncode,'stdout':r.stdout,'stderr':r.stderr[-1000:]}
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:out=dict(pool.map(call,queries.items()))
print(json.dumps(out))'''

if __name__=='__main__':
    result=remote('pumped-piglet',READ,{})
    Path('/private/tmp/action-slice-model-pressure.json').write_text(json.dumps(result,indent=2))
    if result['pods']['exit']==0:
        pods=json.loads(result['pods']['stdout'])['items']
        result['pods']=[{'name':p['metadata']['name'],'node':p['spec'].get('nodeName'),'status':p['status']['phase'],
                        'resources':[c.get('resources',{}) for c in p['spec']['containers']]} for p in pods]
    print(json.dumps(result))
