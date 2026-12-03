"""Inspect GPUs in their owning guests through the existing pinned transport."""
import json
from pathlib import Path
import sys
import subprocess
import os
import argparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "server-migration"))
from start_handoff import remote

GUEST = r'''import json,pathlib,shutil,subprocess,os
out={'hostname':os.uname().nodename,'drm':[],'commands':{}}
for device in pathlib.Path('/sys/class/drm').glob('renderD*'):
 root=device/'device'
 out['drm'].append({'name':device.name,'pci':str(root.resolve()),'values':{name:(root/name).read_text().strip() for name in ('vendor','device','gpu_busy_percent','mem_info_vram_total','mem_info_vram_used') if (root/name).is_file()}})
for name,argv in [('pci',['lspci','-nnk']),('nvidia',['nvidia-smi','--query-gpu=name,uuid,memory.total,memory.used,utilization.gpu,utilization.encoder,utilization.decoder','--format=csv,noheader']),('vaapi',['vainfo','--display','drm','--device','/dev/dri/renderD128'])]:
 if not shutil.which(argv[0]):out['commands'][name]={'available':False};continue
 try:
  r=subprocess.run(argv,capture_output=True,text=True,timeout=12)
  text=r.stdout
  if name=='pci':
   import re
   blocks=re.split(r'\n(?=[0-9a-f]{2}:)',text);text='\n'.join(block for block in blocks if any(word in block.lower() for word in ('vga compatible','display controller','3d controller')))
  out['commands'][name]={'exit':r.returncode,'stdout':text,'stderr':r.stderr}
 except subprocess.TimeoutExpired:out['commands'][name]={'timeout':True}
print(json.dumps(out))'''

CODE = r'''import hashlib,json,pathlib,sys
p=json.load(sys.stdin);state=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((state/'provider-config.json').read_bytes())
release=cfg['dispatch_release'];root=pathlib.Path(release['path'])
for name in ('photo_geometry/remote_transport.py','photo_geometry/local_transport.py'):
 if hashlib.sha256((root/name).read_bytes()).hexdigest()!=release['files'][name]:raise ValueError('transport_changed')
sys.path.insert(0,str(root))
from photo_geometry.remote_transport import Transport,Target
from photo_geometry.local_transport import configure
configure(Transport,Target)
t=Transport(getattr(Target,p['target']),pathlib.Path(cfg['inventory']))
code,raw=t.execute(['/usr/bin/python3','-c',p['guest']],timeout=25,required=False)
print(json.dumps({'exit':code,'result':json.loads(raw) if code==0 else raw.decode(errors='replace')}))'''

HOST_GUEST = r'''import json,subprocess,sys
p=json.load(sys.stdin)
r=subprocess.run(['qm','guest','exec','108','--timeout','20','--','/usr/bin/python3','-c',p['guest']],capture_output=True,text=True,timeout=25)
out={'exit':r.returncode,'stderr':r.stderr}
if r.returncode==0:
 packet=json.loads(r.stdout);out['guest_exit']=packet.get('exitcode');out['result']=json.loads(packet['out-data']) if packet.get('exitcode')==0 else packet
print(json.dumps(out))'''

HOST_DETAIL = r'''import json,pathlib,re,subprocess
out={'iommu_groups':len(list(pathlib.Path('/sys/kernel/iommu_groups').glob('*')))}
for name,argv in [('vms',['qm','list']),('guest108',['qm','config','108']),('pci',['lspci','-nnk'])]:
 r=subprocess.run(argv,capture_output=True,text=True,timeout=15);data=r.stdout
 if name=='guest108':data='\n'.join(line for line in data.splitlines() if line.startswith(('name:','hostpci','agent:','smbios1:','onboot:')))
 if name=='pci':data='\n'.join(block for block in re.split(r'\n(?=[0-9a-f]{2}:)',data) if any(word in block.lower() for word in ('vga compatible','display controller','3d controller')))
 out[name]={'exit':r.returncode,'stdout':data,'stderr':r.stderr}
print(json.dumps(out))'''


def main() -> None:
    """Observe passed-through GPUs only inside their current owning VMs."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--host-inventory", action="store_true")
    args = parser.parse_args()
    if args.host_inventory:
        result = remote("still-fawn", HOST_DETAIL, {})
        (HERE / "private/still-fawn-gpu-owner.json").write_text(json.dumps(result, indent=2))
        print(json.dumps(result))
        return
    result = {}
    for target in ("PUMPED_PIGLET", "STILL_FAWN"):
        try:
            result[target] = remote("pumped-piglet", CODE, {"target": target, "guest": GUEST}) if target == "PUMPED_PIGLET" else remote("still-fawn", HOST_GUEST, {"guest": GUEST})
        except subprocess.CalledProcessError as error:
            result[target] = {"exit": error.returncode, "stderr": error.stderr}
    # VM108's guest agent may be unavailable. Read already-mounted sysfs through
    # the existing node exporter, without opening or changing any GPU device.
    env = {**os.environ, "KUBECONFIG": str(Path.home() / "kubeconfig")}
    command = ["kubectl", "--request-timeout=20s", "-n", "monitoring"]
    pods = json.loads(subprocess.check_output(command + ["get", "pods", "-o", "json"], env=env))
    for pod in pods["items"]:
        if pod["spec"].get("nodeName") != "k3s-vm-still-fawn" or pod["status"].get("phase") != "Running":
            continue
        if not any(container["name"] == "node-exporter" for container in pod["spec"]["containers"]):
            continue
        probe = 'for p in /host/sys/class/drm/renderD*/device; do [ -d "$p" ] || continue; echo "$p"; readlink -f "$p/driver"; for f in vendor device subsystem_vendor subsystem_device gpu_busy_percent mem_info_vram_total mem_info_vram_used; do [ ! -f "$p/$f" ] || { echo "$f"; cat "$p/$f"; }; done; done'
        check = subprocess.run(command + ["exec", pod["metadata"]["name"], "-c", "node-exporter", "--", "sh", "-c", probe], env=env, capture_output=True, text=True, timeout=30)
        result["STILL_FAWN_SYSFS"] = {"pod": pod["metadata"]["name"], "exit": check.returncode, "stdout": check.stdout, "stderr": check.stderr}
        break
    path = HERE / "private/gpus.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
