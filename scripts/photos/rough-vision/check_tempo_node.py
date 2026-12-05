"""Read the inventoried Tempo host/VM state without restarting either."""
import argparse,json,subprocess,time
from pathlib import Path
from enrichment_client import remote
from enrichment_repository import encoded
from rollout_io import seal

CODE=r'''
import json,subprocess,time
out={'observed':time.time()}
for key,cmd in [('host',['uptime']),('vm',['qm','status','108']),('agent',['qm','guest','cmd','108','ping'])]:
 try:
  p=subprocess.run(cmd,capture_output=True,text=True,timeout=10);out[key]={'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
 except subprocess.TimeoutExpired:out[key]={'error':'timeout'}
print(json.dumps(out))
'''
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 try:value=remote('still-fawn',CODE,{})
 except subprocess.CalledProcessError as e:value={'observed':time.time(),'transport_exit':e.returncode,'stderr':e.stderr}
 seal(a.output,encoded(value));print(json.dumps(value))
if __name__=='__main__':main()
