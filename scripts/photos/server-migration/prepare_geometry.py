"""Qualify an immutable aspect-ratio correction on VM105, without selecting it."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

GUEST=r'''import hashlib,json,pathlib,subprocess,sys
p=json.loads(sys.argv[1]);old=pathlib.Path(p['old']);new=pathlib.Path(p['new'])
source=old/'cricket/display_geometry.py'
if hashlib.sha256(source.read_bytes()).hexdigest()!=p['old_sha']:raise ValueError('old_geometry_changed')
if not new.exists():
 new.parent.mkdir(parents=True,exist_ok=True);subprocess.run(['cp','-a',str(old),str(new)],check=True)
target=new/'cricket/display_geometry.py'
if target.read_bytes() not in (source.read_bytes(),p['code'].encode()):raise ValueError('geometry_release_changed')
target.write_text(p['code']);test=new.parent/'test_geometry.py';test.write_text(p['test'])
print(json.dumps({'test':str(test),'old':str(source),'new':str(target)}))
'''

def prepare(backend):
    s=Path('/var/lib/household-video/coordinator-v1');cfgraw=(s/'provider-config.json').read_bytes();cfg=json.loads(cfgraw)
    sys.path.insert(0,cfg['dispatch_release']['path'])
    from photo_geometry.remote_transport import Transport,Target
    from photo_geometry.local_transport import configure
    from photo_geometry.chunk_guard import save
    configure(Transport,Target)
    if backend in cfg.get('disabled_backends',[]):raise ValueError('backend_disabled')
    spec=cfg['backends'][backend];rt=json.loads(Path(spec['runtime']['path']).read_bytes())
    code=Path(__file__).with_name('display_geometry.py').read_text();test=Path(__file__).with_name('test_geometry.py').read_text()
    pin=hashlib.sha256(code.encode()).hexdigest();release=s/'geometry-releases'/pin/backend.replace('/','-');release.mkdir(parents=True,exist_ok=True)
    newroot='/var/tmp/household-video-geometry-'+pin+'/knowledge-index'
    t=Transport(Target(rt['target']),Path(cfg['inventory']))
    oldfile=rt['module_root']+'/cricket/display_geometry.py'
    _,raw=t.execute(['/usr/bin/python3','-c',GUEST,json.dumps({'old':rt['module_root'],'new':newroot,'old_sha':spec['runtime_pins'][oldfile],'code':code,'test':test})],timeout=60)
    files=json.loads(raw)
    env=['/usr/bin/env','PYTHONDONTWRITEBYTECODE=1',*['%s=%s'%x for x in rt['environment'].items()],
         'PYTHONPATH='+':'.join([rt['module_root'],rt['perf_root'],*rt.get('site_paths',[])])]
    test_argv=env+[rt['python'],files['test'],files['old'],files['new'],rt['ffmpeg'],rt['ffprobe']]
    wrapper="import json,subprocess,sys;r=subprocess.run(json.loads(sys.argv[1]),capture_output=True,text=True);print(json.dumps({'exit':r.returncode,'stdout':r.stdout,'stderr':r.stderr}))"
    _,raw=t.execute(['/usr/bin/python3','-c',wrapper,json.dumps(test_argv)],timeout=90)
    execution=json.loads(raw);(release/'tests.log').write_text(json.dumps(execution))
    if execution['exit']:raise ValueError('geometry_qualification_failed')
    tested=json.loads(execution['stdout'])
    if tested!={'tests_run':6,'successful':True}:raise ValueError('qualification_receipt')
    updated=json.loads(json.dumps(rt));updated['module_root']=newroot
    argv=env+['PYTHONPATH='+':'.join([newroot,rt['perf_root'],*rt.get('site_paths',[])]),rt['python'],'-m','cricket.independent_chunks','--qualify-profile']
    for key in ('person_models','pose_models','ffmpeg','ffprobe'):argv+=['--'+key.replace('_','-'),rt[key]]
    _,raw=t.execute(argv,timeout=60);profile=json.loads(raw)
    expected=json.loads(json.dumps(rt['execution_profile']));expected['code_sha256']['cricket.display_geometry']=pin
    if profile!=expected:raise ValueError('unexpected_profile_delta')
    updated['execution_profile']=profile
    updated['qualification_sha256']=hashlib.sha256((release/'tests.log').read_bytes()+pin.encode()).hexdigest()
    pins={name.replace(rt['module_root']+'/',newroot+'/',1) if name.startswith(rt['module_root']+'/') else name:value for name,value in spec['runtime_pins'].items()}
    pins[newroot+'/cricket/display_geometry.py']=pin
    verify="import hashlib,json,pathlib,sys; p=json.loads(sys.argv[1]);\nfor n,h in p.items():\n f=pathlib.Path(n)\n if f.resolve()!=f or hashlib.file_digest(f.open('rb'),'sha256').hexdigest()!=h:raise ValueError('runtime_changed:'+n)\nprint('verified')"
    t.execute(['/usr/bin/python3','-c',verify,json.dumps(pins)],timeout=60)
    save(release/'runtime.json',updated)
    raw=(release/'runtime.json').read_bytes();new=json.loads(cfgraw);new['backends'][backend]['runtime']={'path':str(release/'runtime.json'),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()};new['backends'][backend]['runtime_pins']=pins
    save(release/'prepared-config.json',new);save(release/'before-config.json',cfg)
    save(release/'qualified.json',{'backend':backend,'geometry_sha256':pin,'old_geometry_sha256':spec['runtime_pins'][oldfile],'new_runtime':newroot,'tests_passed':6,'services_changed':False,'source_copied':False})
    print(json.dumps({'prepared':str(release),'tests_passed':6,'services_changed':False}),flush=True)

if __name__=='__main__':
    if '--on-host' in sys.argv:prepare(sys.argv[-1])
    else:
        from start_handoff import HERE, INSTALL, remote
        files={n:(HERE/n).read_text() for n in ('prepare_geometry.py','display_geometry.py','test_geometry.py')}
        pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest();installed=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':files})
        backend=sys.argv[1] if len(sys.argv)>1 else 'pumped-piglet-vm105/cuda'
        launch="import hashlib,json,subprocess,sys;p=json.load(sys.stdin);unit='household-video-geometry-'+hashlib.sha256((p['pin']+p['backend']).encode()).hexdigest()[:12];subprocess.run(['systemd-run','--unit='+unit,'--collect','/usr/bin/python3',p['script'],'--on-host',p['backend']],check=True);print(json.dumps({'unit':unit,'backend':p['backend']}))"
        print(json.dumps(remote('pumped-piglet',launch,{'pin':pin,'script':installed['prepare_geometry.py'],'backend':backend})))
