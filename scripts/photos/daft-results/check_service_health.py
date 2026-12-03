"""Read host and owning guest USE evidence through the selected transport."""
import json
from pathlib import Path
import subprocess
from check_gpus import CODE, remote
PROBE=r'''import json,pathlib,subprocess
out={}
for name in ('loadavg','meminfo','pressure/cpu','pressure/io','pressure/memory'):
 p=pathlib.Path('/proc')/name
 if p.exists():out[name]=p.read_text()
commands={
 'kernel_errors':['journalctl','-k','--since','-30min','-p','warning','-n','35','--no-pager'],
 'k3s':['systemctl','show','k3s','-p','ActiveState','-p','SubState','-p','NRestarts','-p','ExecMainStatus','-p','MemoryCurrent'],
 'k3s_log':['journalctl','-u','k3s','--since','-15min','-p','warning','-n','40','--no-pager'],
 'disk':['df','-h','/'],
 'vmstat':['vmstat','1','3'],
 'processes':['ps','-eo','pid,comm,pcpu,pmem,stat','--sort=-pcpu'],
 'network':['ip','-s','link'],
}
for name,argv in commands.items():
 try:
  p=subprocess.run(argv,capture_output=True,text=True,timeout=8)
  out[name]={'exit':p.returncode,'stdout':'\n'.join(p.stdout.splitlines()[:20]) if name=='processes' else p.stdout,'stderr':p.stderr}
 except (OSError,subprocess.TimeoutExpired) as e:out[name]={'error':str(e)}
print(json.dumps(out))'''

def main() -> None:
    """Read both layers; retain failures as unknown instead of reporting healthy."""
    result={'host':remote('pumped-piglet',PROBE,{})}
    path=Path(__file__).parent/'private/service-health.json'
    path.write_text(json.dumps(result,indent=2))
    try:
        result['guest']=remote('pumped-piglet',CODE,{'target':'PUMPED_PIGLET','guest':PROBE})
    except subprocess.CalledProcessError as error:
        result['guest']={'error':error.stderr,'exit':error.returncode}
    except subprocess.TimeoutExpired:
        result['guest']={'error':'transport_timeout'}
    path.write_text(json.dumps(result,indent=2))
    for layer,value in result.items():
        if layer=='guest':value=value.get('result',value)
        print(json.dumps({layer:{k:v for k,v in value.items() if k not in ('meminfo','network')}}))

if __name__=='__main__':main()
