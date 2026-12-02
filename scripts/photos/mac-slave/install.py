"""Stage/activate the optional Mac worker using native service definitions.

No existing source, fleet, adopter, index or old Mac service is modified.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shlex
import shutil
import subprocess


REMOTE = r'''
import copy,hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);base=pathlib.Path('/var/lib/household-video/coordinator-v1');root=base/'mac-slave'
root.mkdir(mode=0o700,exist_ok=True);release=root/'releases'/p['sha256'];release.mkdir(mode=0o700,parents=True,exist_ok=True)
raw=p['source'].encode();assert hashlib.sha256(raw).hexdigest()==p['sha256']
script=release/'server.py'
if script.exists():assert script.read_bytes()==raw
else:script.write_bytes(raw)
old=json.loads((base/'provider-config.json').read_bytes());backend='mac-slave/cpu';cfg=copy.deepcopy(old)
def save(path,value):path.write_text(json.dumps(value,sort_keys=True,allow_nan=False))
def ref(path):raw=path.read_bytes();return {'path':str(path),'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw)}
prior=old['backends']['chief-horse-host/cpu'];session=json.loads(pathlib.Path(prior['session']['path']).read_bytes())
def rename(value):
 if isinstance(value,dict):return {rename(k):rename(v) for k,v in value.items()}
 if isinstance(value,list):return [rename(v) for v in value]
 return backend if value=='chief-horse-host/cpu' else value
session=rename(session);session['run_id']='household-mac-slave';save(release/'session.json',session)
rt={'backend':backend,'execution_profile':p['profile']};save(release/'runtime.json',rt)
spec=copy.deepcopy(prior);spec.update(runtime=ref(release/'runtime.json'),session=ref(release/'session.json'),offered_increment=p['slots'],admission_basis={'logical_cpus':p['slots'],'mode':'optional single-threaded Mac workers'})
cfg.update(root=str(root),backends={backend:spec},registered_backends=[backend],backend=backend,worker=p['worker'],slots=p['slots'],mac_cache=p['cache'])
if any(p['profile'].get(k)!=v for k,v in cfg['processing_contract'].items()):raise ValueError('processing_contract_changed')
config=root/'config.json'
if config.exists() and json.loads(config.read_bytes())!=cfg and (root/'schedule/scheduler.json').exists():raise ValueError('existing_worker_config_requires_fenced_transition')
save(config,cfg)
subprocess.run(['/usr/bin/env','PYTHONDONTWRITEBYTECODE=1','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site','/usr/bin/python3',str(script),'--root',str(root),'--check'],check=True,stdout=sys.stderr)
unit='[Unit]\nDescription=Optional Mac household chunk assignments\nAfter=network-online.target\n[Service]\nType=simple\nUMask=0077\nEnvironment=PYTHONDONTWRITEBYTECODE=1\nEnvironment=PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site\nExecStart=/usr/bin/python3 '+str(script)+' --root '+str(root)+'\nRestart=on-failure\nRestartSec=5\nKillMode=process\nTimeoutStopSec=infinity\n[Install]\nWantedBy=multi-user.target\n'
if p['activate']:
 path=pathlib.Path('/etc/systemd/system/household-video-mac-dispatch.service')
 if path.exists() and path.read_text()!=unit:raise ValueError('existing_service_requires_fenced_transition')
 path.write_text(unit);subprocess.run(['systemctl','daemon-reload'],check=True)
 subprocess.run(['systemctl','enable','--now','household-video-mac-dispatch.service'],check=True)
print(json.dumps({'root':str(root),'script':str(script),'session':session,'activated':p['activate']}))
'''


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--qualification',type=Path,required=True)
    p.add_argument('--activate',action='store_true')
    a=p.parse_args();here=Path(__file__).resolve().parent
    repository=here.parents[2]
    inventory=(repository/'proxmox/inventory.txt').read_text()
    address=re.search(r'^([0-9.]+)\s+# still-fawn\s*$',inventory,re.M).group(1)
    ssh=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,
         '-o','HostKeyAlias=still-fawn.maas','root@still-fawn.maas']
    pins=json.loads((a.bundle/'files.json').read_bytes())
    for name,pin in pins.items():
        if hashlib.sha256((a.bundle/name).read_bytes()).hexdigest()!=pin:raise ValueError('bundle_changed:'+name)
    base=Path.home()/'Library/Application Support/household-video-slave'
    source=(here/'server.py').read_bytes();worker=(here/'worker.py').read_bytes()
    bundle_sha=hashlib.sha256((a.bundle/'files.json').read_bytes()+worker+source).hexdigest()
    release=base/'releases'/bundle_sha
    if not release.exists():
        release.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(a.bundle,release)
        (release/'worker.py').write_bytes(worker)
    elif (release/'worker.py').read_bytes()!=worker:raise ValueError('immutable_worker_changed')
    runtime=json.loads((release/'runtime.json').read_bytes())
    qualification=json.loads(a.qualification.read_bytes())
    if (qualification.get('execution_profile')!=runtime['execution_profile']
        or qualification.get('backend')!='mac-slave/cpu'
        or qualification.get('chunks')!=2 or qualification.get('samples')!=128
        or not all(qualification.get(k) is True for k in ('generated_only','all_owned_children_reaped',
                   'original_pts_correspondence','join_replay_identical','source_version_unchanged'))
        or any(v for kind in ('replay_stage_deltas','join_stage_deltas') for stages in qualification[kind].values() for v in stages.values())):
        raise ValueError('runtime_qualification_required')
    slots=int(subprocess.check_output(['sysctl','-n','hw.logicalcpu'],text=True))
    cache=base/'cache';cache.mkdir(parents=True,exist_ok=True)
    payload={'source':source.decode(),'sha256':hashlib.sha256(source).hexdigest(),
             'profile':runtime['execution_profile'],'slots':slots,'worker':'mac-'+os.uname().nodename,
             'cache':str(cache),'activate':a.activate}
    result=subprocess.run(ssh+[shlex.join(['/usr/bin/python3','-c',REMOTE])],input=json.dumps(payload),
                          capture_output=True,text=True,check=True,timeout=60)
    server=json.loads(result.stdout)
    (release/'session.json').write_text(json.dumps(server['session'],sort_keys=True,allow_nan=False))
    cfg={**runtime,'module_paths':[str(release/'library'),str(release/'perf')],
         'root':str(base/'worker'),'cache':str(cache),'session':str(release/'session.json'),
         'ssh':ssh,'worker':payload['worker'],'slots':slots,'transfer_timeout':3600,
         'server_root':server['root'],'server_script':server['script'],'server_python':'/usr/bin/python3'}
    config=release/'config.json';config.write_text(json.dumps(cfg,sort_keys=True))
    logs=base/'logs';logs.mkdir(exist_ok=True)
    agent={'Label':'com.panderosystems.household-video-slave','ProgramArguments':[runtime['python'],str(release/'worker.py'),'--config',str(config)],
           'RunAtLoad':True,'KeepAlive':True,'ProcessType':'Standard','ThrottleInterval':5,
           'StandardOutPath':str(logs/'stdout'),'StandardErrorPath':str(logs/'stderr')}
    agent_path=Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist'
    if a.activate:
        if agent_path.exists() and plistlib.loads(agent_path.read_bytes())!=agent:
            raise ValueError('existing_slave_requires_fenced_transition')
        agent_path.write_bytes(plistlib.dumps(agent))
        subprocess.run(['launchctl','bootstrap','gui/'+str(os.getuid()),str(agent_path)],check=True)
    print(json.dumps({'release':str(release),'slots':slots,'activated':a.activate,'server':server['root']}))


if __name__=='__main__':main()
