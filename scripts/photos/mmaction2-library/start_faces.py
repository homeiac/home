"""Start the explicitly requested small native face pass under Piglet ownership."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

INSTALL = r'''import hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);sha=hashlib.sha256(json.dumps(p['files'],sort_keys=True).encode()).hexdigest()
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/face-runs')/(str(time.time_ns())+'-'+sha[:12]);root.mkdir(parents=True)
code=root/'code';code.mkdir()
for name,content in p.pop('files').items():
 f=code/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(content)
(root/'packet.json').write_text(json.dumps(p));unit='household-mmaction-faces-'+root.name
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Nice=10','--property=Environment=DAFT_RUNNER=native','--property=Environment=OMP_NUM_THREADS=1','--property=StandardOutput=append:'+str(root/'run.log'),'--property=StandardError=append:'+str(root/'run.log'),'/var/lib/household-video-daft/venv/bin/python',str(code/'native_faces.py'),str(root)],check=True)
print(json.dumps({'root':str(root),'unit':unit,'mac_required':False}))'''

if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    files = {name: (here/name).read_text() for name in ('native_faces.py', 'contracts.py', 'source_inputs.py')}
    cricket = here.parents[1]/'knowledge-index/cricket'
    for name in ('__init__.py', 'immich_frames.py', 'face_context.py', 'tracking.py', 'ledger.py', 'prepare.py', 'evidence.py'):
        files['cricket/'+name] = (cricket/name).read_text()
    canary = json.loads(Path('/private/tmp/mmaction2-evidence/canary-start.json').read_bytes())
    result = remote('pumped-piglet', INSTALL, {'files': files, 'canary_root': canary['root']})
    Path('/private/tmp/mmaction2-evidence/face-start.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
