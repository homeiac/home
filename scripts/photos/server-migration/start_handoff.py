"""Install the immutable host handoff and pause the idle optional Mac poller."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import shlex
import subprocess
import time

HERE=Path(__file__).resolve().parent
INVENTORY=(HERE.parents[2]/'proxmox/inventory.txt').read_text()

def address(host):return re.search(r'^([0-9.]+)\s+# '+host+r'\s*$',INVENTORY,re.M).group(1)
def ssh(host):return ['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address(host),'-o','HostKeyAlias='+host+'.maas','root@'+host+'.maas']
def remote(host,code,packet):
    r=subprocess.run(ssh(host)+[shlex.join(['/usr/bin/python3','-c',code])],input=json.dumps(packet),text=True,capture_output=True,check=True,timeout=30)
    return json.loads(r.stdout)

INSTALL=r'''import hashlib,json,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path('/root/household-video-relocation/releases')/p['bundle'];root.mkdir(parents=True,exist_ok=True);out={}
for name,content in p['files'].items():
 raw=content.encode();compile(raw,name,'exec');path=root/name
 if path.exists() and path.read_bytes()!=raw:raise ValueError('immutable_script_changed')
 path.write_bytes(raw);out[name]=str(path)
if p.get('keys'):
 keyfile=pathlib.Path('/root/.ssh/known_hosts');old=keyfile.read_text() if keyfile.exists() else '';lines=old.splitlines()
 for key in p['keys']:
  if key not in lines:lines.append(key)
 keyfile.parent.mkdir(mode=0o700,exist_ok=True);keyfile.write_text('\n'.join(lines)+'\n')
print(json.dumps(out))
'''

def main():
    files={name:(HERE/name).read_text() for name in ('freeze_source.py','pull_state.py','activate_destination.py','controller.py','handoff.py','local_transport.py')}
    bundle=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    keys=[]
    for host in ('still-fawn','pumped-piglet','chief-horse','fun-bedbug','pve'):
        result=subprocess.run(['ssh-keygen','-F',host+'.maas'],text=True,capture_output=True)
        if result.returncode:
            result=subprocess.run(['ssh-keygen','-F',address(host)],text=True,capture_output=True)
        if result.returncode:
            result=subprocess.run(ssh('still-fawn')+[shlex.join(['ssh-keygen','-F',host+'.maas'])],text=True,capture_output=True,check=True)
        raw=result.stdout
        found=[host+'.maas,'+address(host)+' '+line.split()[1]+' '+line.split()[2] for line in raw.splitlines() if line and not line.startswith('#')]
        if not found:raise ValueError('trusted_host_key_missing:'+host)
        keys.extend(found)
    source=remote('still-fawn',INSTALL,{'bundle':bundle,'files':{'freeze_source.py':files['freeze_source.py']}})
    target=remote('pumped-piglet',INSTALL,{'bundle':bundle,'files':files,'keys':keys})
    agent=Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist'
    raw=agent.read_bytes();unit=plistlib.loads(raw);cfg=json.loads(Path(unit['ProgramArguments'][-1]).read_bytes());root=Path(cfg['root'])
    spec=importlib.util.spec_from_file_location('slave_worker',HERE.parent/'mac-slave/worker.py');worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
    def idle():
        for path in (root/'jobs').glob('*/process.json'):
            if not (path.parent/'completed.json').exists():raise ValueError('mac_job_still_owned')
            if not worker.group_absent(json.loads(path.read_bytes())['pid']):raise ValueError('mac_model_group_alive')
    idle()
    receipt=Path('/private/tmp/video-mac-relocation-paused.json')
    if not receipt.exists():
        subprocess.run(['launchctl','bootout','gui/'+str(os.getuid()),str(agent)],check=True)
        idle()
        receipt.write_text(json.dumps({'observed':time.time(),'agent_sha256':hashlib.sha256(raw).hexdigest(),
             'config':unit['ProgramArguments'][-1],'root':str(root),'completed':len(list((root/'jobs').glob('*/completed.json'))),'model_signals':0}))
    packet={'source_address':address('still-fawn'),'freeze_script':source['freeze_source.py'],
            'pull_script':target['pull_state.py'],'activation_script':target['activate_destination.py'],'controller_script':target['controller.py']}
    code=r'''import json,pathlib,subprocess,sys
p=json.load(sys.stdin);path=pathlib.Path(p['root'])/'packet.json';raw=json.dumps(p['packet'],sort_keys=True)
if path.exists() and path.read_text()!=raw:raise ValueError('handoff_packet_changed')
path.write_text(raw);unit='household-video-relocate-handoff'
if subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0:raise ValueError('handoff_already_running')
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Type=exec','--property=TimeoutStopSec=infinity','/usr/bin/python3',p['script'],'--packet',str(path)],check=True)
print(json.dumps({'unit':unit,'packet':str(path),'mac_required':False}))
'''
    result=remote('pumped-piglet',code,{'root':str(Path(target['handoff.py']).parent),'script':target['handoff.py'],'packet':packet})
    result.update(bundle=bundle,mac_paused=json.loads(receipt.read_bytes()))
    Path('/private/tmp/video-relocation-handoff-start.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))

if __name__=='__main__':main()
