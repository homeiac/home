"""Publish the already computed canary and canonical faces; no model work."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

INSTALL = r'''import hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);sha=hashlib.sha256(json.dumps(p['files'],sort_keys=True).encode()).hexdigest()
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/publications')/(str(time.time_ns())+'-'+sha[:12]);root.mkdir(parents=True)
code=root/'code';code.mkdir()
for name,content in p.pop('files').items():(code/name).write_text(content)
(root/'openlabel-schema.json').write_text(p.pop('schema'));(root/'packet.json').write_text(json.dumps(p));unit='household-mmaction-publish-'+root.name
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Nice=10','--property=StandardOutput=append:'+str(root/'run.log'),'--property=StandardError=append:'+str(root/'run.log'),'/usr/bin/python3',str(code/'publish_result.py'),str(root)],check=True)
print(json.dumps({'root':str(root),'unit':unit,'mac_required':False}))'''

if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    files = {name: (here/name).read_text() for name in ('publish_result.py', 'contracts.py', 'source_inputs.py', 'openlabel_actions.py')}
    shared = here.parents[1]/'knowledge-index'
    for name in ('openlabel_album.py', 'person_references.py'):
        files[name] = (shared/'memory-acceptance'/name).read_text()
    files['vocabulary.py'] = (shared/'cricket/vocabulary.py').read_text()
    canary = json.loads(Path('/private/tmp/mmaction2-evidence/canary-start.json').read_bytes())
    faces = json.loads(Path('/private/tmp/mmaction2-evidence/face-start.json').read_bytes())
    result = remote('pumped-piglet', INSTALL, {'files': files, 'run': canary['root'],
        'faces': faces['root']+'/native-faces.json',
        'schema': Path('/private/tmp/mmaction2-evidence/upstream/openlabel-schema.json').read_text()})
    Path('/private/tmp/mmaction2-evidence/publication-start.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
