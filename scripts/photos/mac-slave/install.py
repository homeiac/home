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
if config.exists() and json.loads(config.read_bytes())!=cfg and (root/'schedule/scheduler.json').exists():
 if not p.get('upgrade_idle'):raise ValueError('existing_worker_config_requires_fenced_transition')
 previous=json.loads(config.read_bytes());old_backend=previous['backends'][backend]
 if json.loads(pathlib.Path(old_backend['runtime']['path']).read_bytes())!=rt or json.loads(pathlib.Path(old_backend['session']['path']).read_bytes())!=session:raise ValueError('worker_profile_changed')
 candidate=copy.deepcopy(cfg);candidate['backends'][backend]['runtime']=old_backend['runtime'];candidate['backends'][backend]['session']=old_backend['session']
 if candidate!=previous:raise ValueError('idle_upgrade_scope_changed')
 subprocess.run(['systemctl','stop','household-video-mac-dispatch.service'],check=True)
 try:
  journal=json.loads((root/'schedule/scheduler.json').read_bytes())
  if any(parent.get('enrollment') or parent.get('children') or parent['state'] not in ('enrolling','no_claim') for parent in journal['parents']):raise ValueError('worker_has_owned_work')
  sys.path.insert(0,cfg['native_release']['path'])
  from photo_geometry import video_child_controller as children
  for folder in (root/'operations').glob('*'):
   for intent_path in (folder/'fleet-control/children').glob('*/intent.json'):
    intent=json.loads(intent_path.read_bytes());state=children.state(intent['installed'],intent['invocation'],intent['request_sha256'])
    if state['state']!='exited' or state.get('exit')!=0:raise ValueError('enrollment_not_closed')
    proof=json.loads((intent_path.parent/'exit.json').read_bytes());pid=proof['process']['pid']
    scope={};exec(compile(raw,str(script),'exec'),scope)
    if not scope['linux_group_absent'](pid):raise ValueError('enrollment_group_not_reaped')
   result=json.loads((folder/'result.json').read_bytes())
   if result.get('state') not in ('no_ready_source','ready_source_raced','source_held') or result.get('metadata_cleanup',{}).get('all_reaped') is not True:raise ValueError('enrollment_has_claim')
  (release/'previous-config.json').write_bytes(config.read_bytes())
 except BaseException:
  subprocess.run(['systemctl','start','household-video-mac-dispatch.service'],check=True)
  raise
save(config,cfg)
subprocess.run(['/usr/bin/env','PYTHONDONTWRITEBYTECODE=1','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site','/usr/bin/python3',str(script),'--root',str(root),'--check'],check=True,stdout=sys.stderr)
unit='[Unit]\nDescription=Optional Mac household chunk assignments\nAfter=network-online.target\n[Service]\nType=simple\nUMask=0077\nEnvironment=PYTHONDONTWRITEBYTECODE=1\nEnvironment=PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site\nExecStart=/usr/bin/python3 '+str(script)+' --root '+str(root)+'\nRestart=on-failure\nRestartSec=5\nKillMode=process\nTimeoutStopSec=infinity\n[Install]\nWantedBy=multi-user.target\n'
if p['activate']:
 path=pathlib.Path('/etc/systemd/system/household-video-mac-dispatch.service')
 if path.exists() and path.read_text()!=unit:
  if not p.get('upgrade_idle'):raise ValueError('existing_service_requires_fenced_transition')
  (release/'previous-unit.service').write_bytes(path.read_bytes())
 path.write_text(unit);subprocess.run(['systemctl','daemon-reload'],check=True)
 subprocess.run(['systemctl','enable','--now','household-video-mac-dispatch.service'],check=True)
print(json.dumps({'root':str(root),'script':str(script),'session':session,'activated':p['activate']}))
'''


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--qualification',type=Path,required=True)
    p.add_argument('--activate',action='store_true')
    p.add_argument('--upgrade-idle',action='store_true')
    p.add_argument('--worker-only',action='store_true')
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
             'cache':str(cache),'activate':a.activate,'upgrade_idle':a.upgrade_idle}
    existing_agent=Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist'
    paused=False
    if a.upgrade_idle and a.activate and existing_agent.exists():
        previous=plistlib.loads(existing_agent.read_bytes());previous_cfg=json.loads(Path(previous['ProgramArguments'][-1]).read_bytes())
        if any((Path(previous_cfg['root'])/'jobs').glob('*/process.json')):raise ValueError('mac_has_job_history_requires_owned_handoff')
        subprocess.run(['launchctl','bootout','gui/'+str(os.getuid()),str(existing_agent)],check=True)
        paused=True
    try:
        if a.worker_only:
            if not paused:raise ValueError('worker_only_requires_idle_existing_worker')
            server={'root':previous_cfg['server_root'],'script':previous_cfg['server_script'],
                    'session':json.loads(Path(previous_cfg['session']).read_bytes())}
        else:
            result=subprocess.run(ssh+[shlex.join(['/usr/bin/python3','-c',REMOTE])],input=json.dumps(payload),
                                  capture_output=True,text=True)
            if result.returncode:raise RuntimeError(result.stderr)
            server=json.loads(result.stdout)
    except BaseException:
        if paused:subprocess.run(['launchctl','bootstrap','gui/'+str(os.getuid()),str(existing_agent)],check=True)
        raise
    (release/'session.json').write_text(json.dumps(server['session'],sort_keys=True,allow_nan=False))
    cfg={**runtime,'module_paths':[str(release/'library'),str(release/'perf')],
         'root':str(base/'worker'),'cache':str(cache),'session':str(release/'session.json'),
         'ssh':ssh,'worker':payload['worker'],'slots':slots,
         'server_root':server['root'],'server_script':server['script'],'server_python':'/usr/bin/python3',
         'server_environment':{'PYTHONDONTWRITEBYTECODE':'1','PYTHONPATH':'/var/tmp/photo-geometry-20261129-v1/bundle/site'}}
    config=release/'config.json';config.write_text(json.dumps(cfg,sort_keys=True))
    logs=base/'logs';logs.mkdir(exist_ok=True)
    agent={'Label':'com.panderosystems.household-video-slave','ProgramArguments':[runtime['python'],str(release/'worker.py'),'--config',str(config)],
           'RunAtLoad':True,'KeepAlive':True,'ProcessType':'Standard','ThrottleInterval':5,
           'StandardOutPath':str(logs/'stdout'),'StandardErrorPath':str(logs/'stderr')}
    agent_path=Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist'
    if a.activate:
        if agent_path.exists() and plistlib.loads(agent_path.read_bytes())!=agent:
            if not a.upgrade_idle:raise ValueError('existing_slave_requires_fenced_transition')
            previous=plistlib.loads(agent_path.read_bytes());previous_cfg=json.loads(Path(previous['ProgramArguments'][-1]).read_bytes())
            if any((Path(previous_cfg['root'])/'jobs').glob('*/process.json')):raise ValueError('mac_has_job_history_requires_owned_handoff')
            (release/'previous-agent.plist').write_bytes(agent_path.read_bytes())
            if not paused:subprocess.run(['launchctl','bootout','gui/'+str(os.getuid()),str(agent_path)],check=True)
        agent_path.write_bytes(plistlib.dumps(agent))
        subprocess.run(['launchctl','bootstrap','gui/'+str(os.getuid()),str(agent_path)],check=True)
    print(json.dumps({'release':str(release),'slots':slots,'activated':a.activate,'server':server['root']}))


if __name__=='__main__':main()
