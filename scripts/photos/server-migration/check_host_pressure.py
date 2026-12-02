"""Read native Piglet USE counters when a generic diagnostic yields no data."""
import json
from pathlib import Path
from start_handoff import remote

CODE=r'''import json,pathlib,subprocess,time
def snap():
 p=pathlib.Path('/proc');stat=(p/'stat').read_text();vm=dict(line.split() for line in (p/'vmstat').read_text().splitlines());mem=dict((line.split(':')[0],line.split(':')[1].strip()) for line in (p/'meminfo').read_text().splitlines())
 return {'at':time.time(),'cpu':[int(x) for x in stat.splitlines()[0].split()[1:9]],'pressure':{n:(p/'pressure'/n).read_text() for n in ('cpu','memory','io')},'memory':{k:mem[k] for k in ('MemTotal','MemAvailable','SwapTotal','SwapFree')},'vm':{k:int(vm[k]) for k in ('pgmajfault','pswpin','pswpout')},'disks':(p/'diskstats').read_text(),'net':(p/'net/dev').read_text(),'load':(p/'loadavg').read_text()}
a=snap();time.sleep(2);b=snap();delta=[y-x for x,y in zip(a['cpu'],b['cpu'])];total=sum(delta)
out={'observed':b['at'],'interval':b['at']-a['at'],'cpu_busy_pct':100*(total-delta[3]-delta[4])/total,'cpu_iowait_pct':100*delta[4]/total,'pressure':b['pressure'],'memory':b['memory'],'vm_delta':{k:b['vm'][k]-a['vm'][k] for k in a['vm']},'load':b['load'],'disk_counters':[a['disks'],b['disks']],'network_counters':[a['net'],b['net']]}
for name,args in [('storage_errors',['zpool','status','-x']),('storage',['zpool','iostat','-v','1','2']),('kernel_errors',['journalctl','-k','--since','5 minutes ago','-p','err','--no-pager','-n','20'])]:
 r=subprocess.run(args,capture_output=True,text=True,timeout=10);out[name]={'exit':r.returncode,'out':r.stdout,'error':r.stderr}
print(json.dumps(out))
'''
if __name__=='__main__':
    result=remote('pumped-piglet',CODE,{})
    Path('/private/tmp/video-piglet-use-native.json').write_text(json.dumps(result))
    print(json.dumps({k:v for k,v in result.items() if k not in ('disk_counters','network_counters')}))
