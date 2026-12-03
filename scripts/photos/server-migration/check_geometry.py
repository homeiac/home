"""Read selected decoder code and native stream geometry; never read media bytes."""
import json
import sys
from pathlib import Path
from start_handoff import remote

CODE=r'''import json,pathlib,sys
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Transport,Target
from photo_geometry.local_transport import configure
configure(Transport,Target)
t=Transport(Target.PUMPED_PIGLET,pathlib.Path(cfg['inventory']))
spec=cfg['backends']['pumped-piglet-vm105/cuda'];rt=json.loads(pathlib.Path(spec['runtime']['path']).read_bytes())
j=json.loads((pathlib.Path(cfg['root'])/'schedule/scheduler.json').read_bytes());parent=next(p for p in j['parents'] if p.get('caches',{}).get('pumped-piglet-vm105/cuda',{}).get('ready'))
cache=parent['caches']['pumped-piglet-vm105/cuda']['ready']
_,metadata=t.execute([rt['ffprobe'],'-v','error','-select_streams','v:0','-show_entries','stream=width,height,sample_aspect_ratio,display_aspect_ratio,codec_name','-of','json',cache['path']],timeout=30)
_,module=t.execute(['/bin/cat',rt['module_root']+'/cricket/display_geometry.py'])
print(json.dumps({'metadata':json.loads(metadata),'module':module.decode() if isinstance(module,bytes) else module,'runtime':rt,'pins':spec['runtime_pins'],'parent':parent['enrollment_id']}))
'''
if __name__=='__main__':
    if '--selection' in sys.argv:
        code="import json,pathlib; s=pathlib.Path('/var/lib/household-video/coordinator-v1/geometry-releases'); print(json.dumps({str(p):p.read_text()[-4500:] for p in s.glob('*/*/selection.log')}))"
        print(json.dumps(remote('pumped-piglet',code,{})));sys.exit(0)
    if '--unit' in sys.argv:
        code="import json,subprocess,sys;p=json.load(sys.stdin);print(json.dumps({'unit':subprocess.check_output(['systemctl','show',p['unit'],'-p','ActiveState','-p','SubState','-p','ExecMainStatus'],text=True),'log':subprocess.check_output(['journalctl','--no-pager','-n','24','-o','cat','-u',p['unit']],text=True,timeout=10)}))"
        print(json.dumps(remote('pumped-piglet',code,{'unit':sys.argv[-1]})));sys.exit(0)
    if '--qualification' in sys.argv:
        code="import json,pathlib,subprocess; s=pathlib.Path('/var/lib/household-video/coordinator-v1/geometry-releases'); print(json.dumps({'receipts':{str(p):json.loads(p.read_bytes()) for p in s.rglob('*ed.json')},'test_logs':{str(p):p.read_text() for p in s.rglob('tests.log')},'units':subprocess.check_output(['systemctl','list-units','household-video-geometry-*','--no-pager'],text=True)}))"
        print(json.dumps(remote('pumped-piglet',code,{})));sys.exit(0)
    result=remote('pumped-piglet',CODE,{})
    Path('/private/tmp/video-piglet-geometry.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({'metadata':result['metadata'],'parent':result['parent']}))
