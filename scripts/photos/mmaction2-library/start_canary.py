"""Submit one real retained source through Daft, independent of the Mac after launch."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

INSTALL = r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/runs')/(str(time.time_ns())+'-'+p['profile'][:12]);root.mkdir(parents=True);code=root/'code';code.mkdir()
for name,content in p.pop('files').items():(code/name).write_text(content)
(root/'packet.json').write_text(json.dumps(p));unit='household-mmaction-canary-'+root.name
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Nice=10','--property=StandardOutput=append:'+str(root/'run.log'),'--property=StandardError=append:'+str(root/'run.log'),'/usr/bin/python3',str(code/'run_canary.py'),str(root)],check=True)
print(json.dumps({'root':str(root),'unit':unit,'mac_required':False}))'''

if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    files = {name: (here/name).read_text() for name in
             ('run_pipeline.py', 'contracts.py', 'daft_stage.py', 'source_inputs.py', 'run_canary.py')}
    profile = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    runtime = json.loads(Path('/private/tmp/mmaction2-evidence/runtime-start.json').read_bytes())
    result = remote('pumped-piglet', INSTALL, {'files': files, 'profile': profile,
        'runtime_root': runtime['root'], 'asset': '08b4b842-3989-44bd-8f32-0695bd8b14aa'})
    Path('/private/tmp/mmaction2-evidence/canary-start.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
