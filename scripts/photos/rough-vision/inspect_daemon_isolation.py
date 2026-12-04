"""Verify the rough daemon cgroup has no inference worker or SSH API process."""
import argparse
import json
from pathlib import Path
import sys
import time
from rollout_io import seal
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
READ=r'''
import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);unit='household-video-rough.service'
group=subprocess.check_output(['systemctl','show',unit,'-p','ControlGroup','--value'],text=True).strip()
if not group.startswith('/system.slice/household-video-rough.service'):raise ValueError('unexpected_cgroup')
members=[]
for path in (pathlib.Path('/sys/fs/cgroup')/group.lstrip('/')).rglob('cgroup.procs'):
 for text in path.read_text().split():
  try:argv=pathlib.Path('/proc',text,'cmdline').read_bytes().rstrip(b'\0').decode().split('\0')
  except FileNotFoundError:continue
  if any('rollout_'+name+'.py' in a for a in argv for name in ('worker','prepare','infer')):raise ValueError('compute_in_daemon_cgroup')
  if p['server_script'] in argv and '--daemon' not in argv:raise ValueError('api_in_daemon_cgroup')
  members.append({'pid':int(text),'argv':argv})
print(json.dumps({'observed':time.time(),'cgroup':group,'members':members,'no_compute_or_api_in_daemon_cgroup':True}))
'''
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);a=p.parse_args();result=remote('pumped-piglet',READ,json.loads(a.config.read_bytes()))
 seal(a.config.parent/('daemon-isolation-'+str(time.time_ns())+'.json'),encoded(result));print(json.dumps(result))
