"""Reconnect the preserved optional Mac worker only after Piglet activation."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shlex
import subprocess

def main():
    repo=Path(__file__).resolve().parents[3]
    address=re.search(r'^([0-9.]+)\s+# pumped-piglet\s*$',(repo/'proxmox/inventory.txt').read_text(),re.M).group(1)
    ssh=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=pumped-piglet.maas','root@pumped-piglet.maas']
    code="import json,pathlib,subprocess;p=pathlib.Path('/var/lib/household-video/coordinator-v1/RELOCATED_ACTIVE');v=json.loads(p.read_bytes());assert subprocess.check_output(['systemctl','show','household-video-chunks.service','-p','MainPID','--value'],text=True).strip()!='0';print(json.dumps(v))"
    subprocess.run(ssh+[shlex.join(['/usr/bin/python3','-c',code])],check=True,capture_output=True,text=True,timeout=20)
    proof=json.loads(Path('/private/tmp/video-mac-relocation-paused.json').read_bytes())
    agent=Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist';raw=agent.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=proof['agent_sha256']:raise ValueError('mac_selection_changed')
    unit=plistlib.loads(raw);cfg=json.loads(Path(proof['config']).read_bytes());cfg['ssh']=ssh
    worker=Path(unit['ProgramArguments'][1]).read_bytes()
    release=Path(proof['root']).parent/'releases'/hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()+worker).hexdigest()
    release.mkdir(parents=True,exist_ok=True);(release/'previous-agent.plist').write_bytes(raw)
    (release/'worker.py').write_bytes(worker);(release/'config.json').write_text(json.dumps(cfg,sort_keys=True))
    replacement={**unit,'ProgramArguments':[unit['ProgramArguments'][0],str(release/'worker.py'),'--config',str(release/'config.json')]}
    temp=agent.with_suffix('.tmp');temp.write_bytes(plistlib.dumps(replacement));temp.replace(agent)
    subprocess.run(['launchctl','bootstrap','gui/'+str(os.getuid()),str(agent)],check=True)
    result={'coordinator':'pumped-piglet.maas','source':'pumped-piglet.maas','mac_role':'optional_worker','completed_chunks_preserved':proof['completed'],'worker_sha256':hashlib.sha256(worker).hexdigest()}
    Path('/private/tmp/video-mac-piglet-connected.json').write_text(json.dumps(result));print(json.dumps(result))

if __name__=='__main__':main()
