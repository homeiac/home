"""Read Piglet worker readiness without reading or copying authentication files."""
import argparse
import json
from pathlib import Path
import subprocess
import time
from enrichment_client import remote
from enrichment_repository import encoded
from rollout_io import seal

HOST = r'''
import importlib.util,json,pathlib,shutil,subprocess,time
def run(argv):
 p=subprocess.run(argv,capture_output=True,text=True,timeout=20)
 return {'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
print(json.dumps({'observed':time.time(),'capacity':run(['uptime']),
 'memory':run(['free','-m']),
 'services':run(['systemctl','show','household-video-index','household-video-rough','video-enrichment-health.timer','-p','Id,ActiveState,MainPID,NRestarts']),
 'runtimes':[{ 'python':str(p),'probe':run([str(p),'-c',"import importlib.util,json;print(json.dumps({n:bool(importlib.util.find_spec(n)) for n in ('daft','psycopg','PIL')}))"])} for p in pathlib.Path('/opt/photo-enrichment').glob('*/venv/bin/python')],
 'codex_path':shutil.which('codex')}))
'''

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
 report={'host':remote('pumped-piglet',HOST,{})}
 command=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig')]
 p=subprocess.run(command+['get','pods','-n','claudecodeui','-l','app=video-codex-agent','-o','json'],capture_output=True,text=True,check=True,timeout=30)
 pods=[]
 for pod in json.loads(p.stdout)['items']:
  item={'name':pod['metadata']['name'],'node':pod['spec'].get('nodeName'),'phase':pod['status']['phase'],
        'containers':[{k:v for k,v in c.items() if k in ('name','ready','restartCount','state')} for c in pod['status'].get('containerStatuses',[])]}
  if item['phase']=='Running':
   probe=subprocess.run(command+['exec','-n','claudecodeui',item['name'],'-c','implementer','--','sh','-c',
     'CODEX_HOME=/state/implementer/.codex /state/bin/codex login status; command -v python3; command -v uv; /state/bin/codex --version'],capture_output=True,text=True,timeout=30)
   item['probe']={'exit':probe.returncode,'stdout':probe.stdout,'stderr':probe.stderr}
  pods.append(item)
 report['pods']=pods;seal(args.output,encoded(report));print(json.dumps(report))

if __name__=='__main__':main()
