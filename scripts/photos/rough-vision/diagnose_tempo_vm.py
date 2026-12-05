"""Read VM108 QMP errors and host storage status; never resume or restart it."""
import argparse,json
from pathlib import Path
from enrichment_client import remote
from enrichment_repository import encoded
from rollout_io import seal

CODE=r'''
import json,socket,subprocess,time,pathlib
out={'observed':time.time()}
try:
 s=socket.socket(socket.AF_UNIX);s.settimeout(5);s.connect('/var/run/qemu-server/108.qmp');f=s.makefile('rwb',buffering=0)
 out['greeting']=json.loads(f.readline())
 for i,command in enumerate(('qmp_capabilities','query-status','query-block')):
  f.write((json.dumps({'execute':command,'id':i})+'\n').encode())
  while True:
   value=json.loads(f.readline())
   if value.get('id')==i:out[command]=value;break
 s.close()
except Exception as e:out['qmp_error']=type(e).__name__
for key,cmd in [('storage',['zpool','status','-x']),('vm_log',['journalctl','-u','108.scope','-n','30','--no-pager']),('kernel',['journalctl','-k','--since','-40min','-p','err','--no-pager'])]:
 p=subprocess.run(cmd,capture_output=True,text=True,timeout=10);out[key]={'exit':p.returncode,'stdout':p.stdout[-12000:],'stderr':p.stderr}
print(json.dumps(out))
'''
def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 value=remote('still-fawn',CODE,{});seal(a.output,encoded(value));print(json.dumps(value))
if __name__=='__main__':main()
