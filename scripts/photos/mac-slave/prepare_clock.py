"""Qualify an immutable native Mac assembly changing only its stream-clock reader."""
import ast
import hashlib
import inspect
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
from clock_stream import stream_clock


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__=='__main__':
    here=Path(__file__).resolve().parent;agent_path=Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist'
    agent_raw=agent_path.read_bytes();agent=plistlib.loads(agent_raw);oldpath=Path(agent['ProgramArguments'][-1]);oldraw=oldpath.read_bytes();cfg=json.loads(oldraw)
    original=Path(cfg['module_paths'][0])/'cricket/whole_video.py'
    if sha(original)!=cfg['execution_profile']['assembly_sha256']:raise ValueError('original_assembly_pin')
    text=original.read_text();nodes=[node for node in ast.parse(text).body if isinstance(node,ast.FunctionDef) and node.name=='stream_clock']
    if len(nodes)!=1:raise ValueError('clock_function_scope')
    node=nodes[0];lines=text.splitlines(keepends=True);candidate=''.join(lines[:node.lineno-1])+inspect.getsource(stream_clock)+''.join(lines[node.end_lineno:])
    compile(candidate,str(original),'exec');pin=hashlib.sha256(candidate.encode()).hexdigest()
    destination=Path.home()/'Library/Application Support/household-video-slave/releases'/('clock-'+pin);destination.mkdir(parents=True,exist_ok=True)
    modules=[]
    for path in cfg['module_paths']:
        source=Path(path);target=destination/source.name
        if not target.exists():shutil.copytree(source,target,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        modules.append(str(target))
    target=Path(modules[0])/'cricket/whole_video.py'
    if target.read_text() not in (text,candidate):raise ValueError('immutable_clock_assembly_changed')
    target.write_text(candidate)
    for old,new in zip(cfg['module_paths'],modules):
        for path in Path(old).rglob('*.py'):
            rel=path.relative_to(old)
            if str(rel)!='cricket/whole_video.py' and sha(path)!=sha(Path(new)/rel):raise ValueError('unrelated_module_change')
    env={**os.environ,'PYTHONPATH':':'.join(modules),'PYTHONDONTWRITEBYTECODE':'1'};python=agent['ProgramArguments'][0]
    command=[python,'-m','cricket.independent_chunks','--qualify-profile']
    for key,value in cfg['parameters'].items():command+=['--'+key.replace('_','-'),value]
    profile=json.loads(subprocess.check_output(command,env=env,text=True))
    expected=json.loads(json.dumps(cfg['execution_profile']));expected['assembly_sha256']=pin
    if profile!=expected:raise ValueError('unrelated_profile_change')
    # Independently execute the newly installed function on the actual retained
    # AVI using this worker's ffprobe, and compare the registered rational plan.
    asset='4ba99e0a-35f5-491f-b60d-c1d4f7ac28de'
    requests=[json.loads(p.read_bytes()) for p in (Path(cfg['root'])/'jobs').glob('*/request.json')]
    request=next(r for r in reversed(requests) if r['plan']['asset']==asset);plan=request['plan'];source=Path(request['cache']['path'])
    with source.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=plan['source_sha256']:raise ValueError('real_source_changed')
    probe="import json,sys;from pathlib import Path;from cricket.whole_video import stream_clock;print(json.dumps([str(v) for v in stream_clock(Path(sys.argv[1]),Path(sys.argv[2]))]))"
    clock=json.loads(subprocess.check_output([python,'-c',probe,str(source),cfg['parameters']['ffprobe']],env=env,text=True))
    if clock!=[str(plan['origin_pts']),plan['time_base'],plan['duration']]:raise ValueError('real_worker_clock_not_equivalent')
    worker=Path(agent['ProgramArguments'][1]);(destination/'worker.py').write_bytes(worker.read_bytes())
    new={**cfg,'module_paths':modules,'execution_profile':profile};config=destination/'config.json';config.write_text(json.dumps(new,sort_keys=True))
    newagent={**agent,'ProgramArguments':[python,str(destination/'worker.py'),'--config',str(config)]};(destination/'agent.plist').write_bytes(plistlib.dumps(newagent))
    receipt={'destination':str(destination),'old_config':str(oldpath),'old_config_sha256':hashlib.sha256(oldraw).hexdigest(),'agent':str(agent_path),'agent_sha256':hashlib.sha256(agent_raw).hexdigest(),'new_config_sha256':sha(config),'geometry_sha256':profile['code_sha256']['cricket.display_geometry'],'clock_assembly_sha256':pin,'profile':profile,'old_profile':cfg['execution_profile'],'real_clock':clock,'source_sha256':plan['source_sha256']}
    (destination/'prepared.json').write_text(json.dumps(receipt,sort_keys=True));Path('/private/tmp/video-mac-clock-prepared.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps({'destination':str(destination),'profile_delta':'assembly_clock_only','real_clock':clock,'services_changed':False}))
