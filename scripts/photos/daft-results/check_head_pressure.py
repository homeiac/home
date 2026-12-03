"""Measure Ray head process CPU/memory and VM pressure without expensive Ray CLI probes."""
import json
import os
from pathlib import Path
import subprocess
from check_api import kubectl_command

READ=r'''import json,pathlib,time,os
def snapshot():
 rows={}
 for path in pathlib.Path('/proc').glob('[0-9]*'):
  try:
   status=dict(line.split(':',1) for line in (path/'status').read_text().splitlines() if ':' in line)
   command=(path/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
   kind='health-check' if 'health-check' in command else 'ray-client' if 'ray.util.client.server' in command else status['Name'].strip()
   stat=(path/'stat').read_text().split(') ',1)[1].split()
   rows[path.name]={'kind':kind,'ticks':int(stat[11])+int(stat[12]),'rss_kib':int(status.get('VmRSS','0 kB').split()[0]),'swap_kib':int(status.get('VmSwap','0 kB').split()[0])}
  except (OSError,ValueError,KeyError):pass
 return rows
before=snapshot();start=time.monotonic();time.sleep(2);after=snapshot();elapsed=time.monotonic()-start
for pid,row in after.items():row['cpu_cores']=(row['ticks']-before.get(pid,row)['ticks'])/os.sysconf('SC_CLK_TCK')/elapsed
mem=dict(line.split(':',1) for line in pathlib.Path('/proc/meminfo').read_text().splitlines())
out={'seconds':elapsed,'memory':{k:mem[k].strip() for k in ('MemTotal','MemAvailable','SwapTotal','SwapFree')},
 'pressure':{n:pathlib.Path('/proc/pressure',n).read_text() for n in ('cpu','memory','io')},
 'processes':sorted(after.values(),key=lambda row:row['rss_kib'],reverse=True)}
print(json.dumps(out))'''

if __name__=='__main__':
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')};prefix=kubectl_command()+['--request-timeout=15s','-n','claudecodeui']
    pods=json.loads(subprocess.check_output(prefix+['get','pods','-l','app.kubernetes.io/component=head,app.kubernetes.io/instance=household-video-daft','-o','json'],env=env,text=True,timeout=20))['items']
    pod=next(p for p in pods if p['status']['phase']=='Running')
    p=subprocess.run(prefix+['exec',pod['metadata']['name'],'-c','ray-head','--','python','-c',READ],env=env,text=True,capture_output=True,timeout=25)
    p.check_returncode();value=json.loads(p.stdout)
    (Path(__file__).parent/'private/head-pressure.json').write_text(json.dumps(value,indent=2));print(json.dumps(value))
