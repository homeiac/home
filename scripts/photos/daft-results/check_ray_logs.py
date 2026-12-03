"""Retain Daft/Ray startup failures and current node conditions read-only."""
import json
import os
from pathlib import Path
import subprocess

def main() -> None:
    """Read bounded log tails, never credentials or canonical video state."""
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    queries={
        'nodes':['get','nodes','-o','wide'],
        'head':['-n','claudecodeui','logs','deployment/household-video-daft-head','--tail=45'],
        'worker':['-n','claudecodeui','logs','deployment/household-video-daft-worker','--tail=45'],
        'job':['-n','claudecodeui','logs','job/household-video-daft-job','-c','main','--tail=45'],
        'prior_job':['-n','claudecodeui','logs','job/household-video-daft-job','-c','main','--previous','--tail=45'],
    }
    result={}
    for name,args in queries.items():
        try:
            p=subprocess.run(['kubectl','--request-timeout=10s',*args],env=env,capture_output=True,text=True,timeout=15)
            result[name]={'exit':p.returncode,'out':p.stdout,'error':p.stderr}
        except subprocess.TimeoutExpired:
            result[name]={'error':'timeout'}
    (Path(__file__).parent/'private/ray-logs.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))

if __name__=='__main__':main()
