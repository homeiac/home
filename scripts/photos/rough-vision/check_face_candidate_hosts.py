"""Read capacity and PCI graphics on the two candidate Proxmox hosts."""
from concurrent.futures import ThreadPoolExecutor
import json
from query_video_example import remote

READ=r'''
import json,os,re,subprocess,time
from pathlib import Path

def cpu():
    values=[int(v) for v in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]
    return sum(values),values[3],values[4]

model=next(line.partition(':')[2].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
           if line.startswith('model name'))
cards=[]
devices={}
try:
    for row in subprocess.check_output(['lspci','-nn'],text=True,timeout=5).splitlines():
        devices[row.split()[0]]=row
except (FileNotFoundError,subprocess.CalledProcessError):
    pass
for dev in sorted(Path('/sys/bus/pci/devices').glob('*')):
    if (dev/'class').read_text().strip()[:4]!='0x03':continue
    cards.append({'id':dev.name,'description':devices.get(dev.name.removeprefix('0000:')),
                  'vendor':(dev/'vendor').read_text().strip(),'device':(dev/'device').read_text().strip(),
                  'driver':(dev/'driver').resolve().name if (dev/'driver').exists() else None,
                  'render_nodes':[entry.name for entry in (dev/'drm').glob('renderD*')]})
memory={line.split(':')[0]:int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
        if line.startswith(('MemTotal:','MemAvailable:'))}
a=cpu()
time.sleep(5)
b=cpu()
delta=b[0]-a[0]
print(json.dumps({'cpu_model':model,'logical_cpus':os.cpu_count(),'kernel':os.uname().release,
                  'cpu_busy_percent':round(100*(delta-(b[1]-a[1])-(b[2]-a[2]))/delta,1),
                  'cpu_iowait_percent':round(100*(b[2]-a[2])/delta,1),
                  'memory_gib':round(memory['MemTotal']/1048576,2),
                  'available_gib':round(memory['MemAvailable']/1048576,2),
                  'graphics':cards}))
'''

def inspect(host):
    try:
        return host,remote(host,READ,{})
    except Exception as exc:
        return host,{'unavailable':type(exc).__name__}

def main() -> None:
    """Read both inventoried hosts via the protected SSH transport."""
    with ThreadPoolExecutor(max_workers=2) as executor:
        results=dict(executor.map(inspect,('chief-horse','fun-bedbug')))
    print(json.dumps(results,indent=2))


if __name__=='__main__':
    main()
