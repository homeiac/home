"""Qualify the existing Mac runtime with only the corrected geometry module."""
import hashlib
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import shlex

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--refresh-server-rpc',action='store_true')
    args=parser.parse_args()
    here=Path(__file__).resolve().parent
    agent_path=Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist'
    agent_raw=agent_path.read_bytes();agent=plistlib.loads(agent_raw);old_path=Path(agent['ProgramArguments'][-1]);old_raw=old_path.read_bytes();cfg=json.loads(old_raw)
    geometry=here.parent/'server-migration/display_geometry.py';pin=sha(geometry)
    rpc=None
    if args.refresh_server_rpc:
        from select_geometry import validate_rpc
        server_pin=sha(here/'server.py')
        read="import hashlib,json,pathlib,re,subprocess; s=subprocess.check_output(['systemctl','show','household-video-mac-dispatch.service','-p','ExecStart','--value'],text=True); p=pathlib.Path(re.search(r'(/var/lib/household-video/coordinator-v1/mac-slave/releases/[a-f0-9]+/server.py)',s).group(1)); print(json.dumps({'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}))"
        selected=json.loads(subprocess.check_output(cfg['ssh']+[shlex.join(['/usr/bin/python3','-c',read])],text=True,timeout=20))
        rpc={'path':'/var/lib/household-video/coordinator-v1/mac-slave/releases/'+server_pin+'/server.py','sha256':server_pin}
        validate_rpc(rpc,selected['path'],selected['sha256'])
    destination=Path.home()/'Library/Application Support/household-video-slave/releases'/('geometry-'+pin+('-rpc-'+rpc['sha256'][:12] if rpc else ''))
    destination.mkdir(parents=True,exist_ok=True)
    module_paths=[]
    for original in cfg['module_paths']:
        source=Path(original);target=destination/source.name
        if not target.exists():shutil.copytree(source,target,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        module_paths.append(str(target))
    old_geometry=Path(cfg['module_paths'][0])/'cricket/display_geometry.py'
    if sha(old_geometry)!=cfg['execution_profile']['code_sha256']['cricket.display_geometry']:raise ValueError('old_geometry_pin')
    target=Path(module_paths[0])/'cricket/display_geometry.py'
    if sha(target) not in (sha(old_geometry),pin):raise ValueError('prepared_geometry_changed')
    target.write_bytes(geometry.read_bytes())
    env={**os.environ,'PYTHONPATH':':'.join(module_paths),'PYTHONDONTWRITEBYTECODE':'1'}
    python=agent['ProgramArguments'][0];params=cfg['parameters']
    test=subprocess.run([python,str(here.parent/'server-migration/test_geometry.py'),str(old_geometry),str(target),params['ffmpeg'],params['ffprobe']],env=env,capture_output=True,text=True)
    (destination/'qualification.log').write_text(test.stdout+test.stderr)
    if test.returncode:raise ValueError('native_geometry_tests_failed')
    command=[python,'-m','cricket.independent_chunks','--qualify-profile']
    for key,value in params.items():command+=['--'+key.replace('_','-'),value]
    result=subprocess.run(command,env=env,capture_output=True,text=True,check=True);profile=json.loads(result.stdout)
    expected=json.loads(json.dumps(cfg['execution_profile']));expected['code_sha256']['cricket.display_geometry']=pin
    if profile!=expected:raise ValueError('unrelated_profile_change')
    for original,new in zip(cfg['module_paths'],module_paths):
        for path in Path(original).rglob('*.py'):
            relative=path.relative_to(original)
            if str(relative)=='cricket/display_geometry.py':continue
            if sha(path)!=sha(Path(new)/relative):raise ValueError('unrelated_module_change')
    worker=Path(agent['ProgramArguments'][1]);(destination/'worker.py').write_bytes(worker.read_bytes())
    new={**cfg,'module_paths':module_paths,'execution_profile':profile}
    if rpc:new['server_script']=rpc['path']
    config=destination/'config.json';config.write_text(json.dumps(new,sort_keys=True))
    new_agent={**agent,'ProgramArguments':[python,str(destination/'worker.py'),'--config',str(config)]}
    (destination/'agent.plist').write_bytes(plistlib.dumps(new_agent))
    receipt={'destination':str(destination),'old_config':str(old_path),'old_config_sha256':hashlib.sha256(old_raw).hexdigest(),'agent':str(agent_path),'agent_sha256':hashlib.sha256(agent_raw).hexdigest(),'new_config_sha256':sha(config),'geometry_sha256':pin,'profile':profile,'old_profile':cfg['execution_profile'],'tests':6}
    if rpc:receipt['server_rpc']=rpc
    (destination/'prepared.json').write_text(json.dumps(receipt,sort_keys=True))
    Path('/private/tmp/video-mac-geometry-prepared.json').write_text(json.dumps(receipt));print(json.dumps({'destination':str(destination),'geometry':pin,'tests':6,'profile_delta':'geometry_only','services_changed':False}))
