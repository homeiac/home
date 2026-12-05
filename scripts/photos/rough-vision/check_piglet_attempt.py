"""Read a Piglet attempt's saved state without exposing prompts or credentials."""
import argparse,json,subprocess
from pathlib import Path
from rollout_io import seal
from enrichment_repository import encoded

def main():
 p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
 plan=json.loads(args.plan.read_bytes());cmd=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig')]
 pods=json.loads(subprocess.check_output(cmd+['get','pods','-n','claudecodeui','-l','app=video-codex-agent','-o','json'],text=True))['items']
 pod=next(x for x in pods if x['status']['phase']=='Running')['metadata']['name']
 code='''import json,pathlib,sys,time
r=pathlib.Path(sys.argv[1]);files=[]
for p in r.rglob('*'):
 if p.is_file():files.append({'file':str(p.relative_to(r)),'size':p.stat().st_size,'modified':p.stat().st_mtime})
print(json.dumps({'observed':time.time(),'files':files,'result':json.loads((r/'provider/result.json').read_bytes()) if (r/'provider/result.json').exists() else None,
'processes':[{'pid':x.name,'comm':(x/'comm').read_text().strip()} for x in pathlib.Path('/proc').iterdir() if x.name.isdigit() and (x/'comm').exists()]}))'''
 result=subprocess.run(cmd+['exec','-n','claudecodeui',pod,'-c','implementer','--','python3','-c',code,plan['output']],capture_output=True,text=True,timeout=30,check=True)
 value=json.loads(result.stdout);seal(args.output,encoded(value));print(json.dumps(value))

if __name__=='__main__':main()
