"""Enable direct Piglet media reads only at an empty Mac executor boundary."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import shlex
import subprocess


def main():
    here=Path(__file__).resolve().parent;repo=here.parents[2]
    inventory=(repo/'proxmox/inventory.txt').read_text()
    address=re.search(r'^([0-9.]+)\s+# pumped-piglet\s*$',inventory,re.M).group(1)
    source_ssh=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=pumped-piglet.maas','root@pumped-piglet.maas']
    probe="import pathlib,subprocess;pid=int(subprocess.check_output(['systemctl','show','photo-enrichment-gui.service','--property=MainPID','--value']));a=pathlib.Path('/proc',str(pid),'cmdline').read_bytes().split(b'\\0');r=[a[i+1] for i,x in enumerate(a[:-1]) if x==b'--library']+[x.split(b'=',1)[1] for x in a if x.startswith(b'--library=')];assert len(r)==1 and pathlib.Path(r[0].decode()).is_dir();print('piglet_original_library_verified')"
    subprocess.run(source_ssh+[shlex.join(['/usr/bin/python3','-c',probe])],check=True,timeout=20)
    agent=Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist';old=agent.read_bytes();unit=plistlib.loads(old);cfg=json.loads(Path(unit['ProgramArguments'][-1]).read_bytes());root=Path(cfg['root'])
    spec=importlib.util.spec_from_file_location('worker',here/'worker.py');worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
    def idle():
        for p in (root/'jobs').glob('*/process.json'):
            if not (p.parent/'completed.json').exists():raise ValueError('mac_owned_work_not_finished')
            state=json.loads(p.read_bytes())
            if not worker.group_absent(state['pid']):raise ValueError('mac_model_group_present')
    idle()
    server=(here/'server.py').read_bytes();pin=hashlib.sha256(server).hexdigest();script=cfg['server_root']+'/releases/'+pin+'/server.py'
    upload="import hashlib,json,pathlib,sys;p=json.load(sys.stdin);raw=p['source'].encode();assert hashlib.sha256(raw).hexdigest()==p['sha256'];compile(raw,p['path'],'exec');f=pathlib.Path(p['path']);f.parent.mkdir(parents=True,exist_ok=True);assert not f.exists() or f.read_bytes()==raw;f.write_bytes(raw)"
    subprocess.run(cfg['ssh']+[shlex.join(['/usr/bin/python3','-c',upload])],input=json.dumps({'source':server.decode(),'sha256':pin,'path':script}),text=True,check=True,timeout=30)
    raw=(here/'worker.py').read_bytes();release=root.parent/'releases'/hashlib.sha256(raw+server+old).hexdigest();release.mkdir(parents=True,exist_ok=True)
    target=release/'worker.py'
    if target.exists() and target.read_bytes()!=raw:raise ValueError('immutable_worker_changed')
    target.write_bytes(raw);(release/'previous-agent.plist').write_bytes(old)
    cfg.update(source_ssh=source_ssh,server_script=script);config=release/'config.json';config.write_text(json.dumps(cfg,sort_keys=True))
    replacement={**unit,'ProgramArguments':[unit['ProgramArguments'][0],str(target),'--config',str(config)]}
    subprocess.run(['launchctl','bootout','gui/'+str(os.getuid()),str(agent)],check=True)
    try:
        idle()
        if agent.read_bytes()!=old:raise ValueError('worker_selection_changed')
        tmp=agent.with_suffix('.tmp');tmp.write_bytes(plistlib.dumps(replacement));tmp.replace(agent)
        subprocess.run(['launchctl','bootstrap','gui/'+str(os.getuid()),str(agent)],check=True)
    except BaseException:
        agent.write_bytes(old);subprocess.run(['launchctl','bootstrap','gui/'+str(os.getuid()),str(agent)],check=True);raise
    receipt={'source':'pumped-piglet.maas','media_relay_through_still_fawn':False,'worker_sha256':hashlib.sha256(raw).hexdigest(),'server_endpoint_sha256':pin,'model_signals':0,'completed_chunks_preserved':len(list((root/'jobs').glob('*/completed.json')))}
    Path('/private/tmp/video-mac-direct-source-enabled.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))


if __name__=='__main__':main()
