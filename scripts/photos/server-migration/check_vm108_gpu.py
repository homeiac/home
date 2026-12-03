"""Read AMD driver binding and boot errors inside VM108, never on its Proxmox host."""
import json
from pathlib import Path
from start_handoff import remote

GUEST=r'''import json,pathlib,subprocess,time
out={'observed':time.time(),'boot':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'drm':[str(p) for p in pathlib.Path('/dev/dri').glob('*')],'commands':[],'pci':[]}
for argv in (['uname','-r'],['lspci','-nnk','-d','1002:'],['modinfo','-F','filename','amdgpu'],['lsmod'],['journalctl','-k','-b','--no-pager','--grep','(?i)amdgpu.*(failed|error|firmware|bios|atom|vram)|drm.*(error|failed)|ROM|BAR.*failed']):
 p=subprocess.run(argv,capture_output=True,text=True,timeout=10);out['commands'].append({'argv':argv,'exit':p.returncode,'stdout':p.stdout if argv[0]!='lsmod' else '\n'.join(line for line in p.stdout.splitlines() if any(v in line for v in ('amdgpu','radeon','drm','ttm'))),'stderr':p.stderr})
for p in pathlib.Path('/sys/bus/pci/devices').iterdir():
 if (p/'vendor').read_text().strip()!='0x1002':continue
 out['pci'].append({'address':p.name,'device':(p/'device').read_text().strip(),'class':(p/'class').read_text().strip(),'driver':str((p/'driver').resolve()) if (p/'driver').exists() else None,'resource':(p/'resource').read_text()})
print(json.dumps(out))'''

READ=r'''import json,pathlib,sys
p=json.load(sys.stdin);cfg=json.loads(pathlib.Path('/var/lib/household-video/coordinator-v1/provider-config.json').read_bytes());sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Transport,Target
_,raw=Transport(Target.STILL_FAWN,pathlib.Path(cfg['inventory'])).execute(['/usr/bin/python3','-c',p['guest']],timeout=25)
print(raw.decode())'''

if __name__=='__main__':
    value=remote('pumped-piglet',READ,{'guest':GUEST});Path('/private/tmp/video-vm108-gpu-current.json').write_text(json.dumps(value,indent=2));print(json.dumps(value))
