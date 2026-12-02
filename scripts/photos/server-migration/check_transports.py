"""Probe only the selected backend SSH control paths; never start a model."""
import json
from pathlib import Path
import subprocess
from start_handoff import ssh

CODE=r'''import json,pathlib,subprocess,sys
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Transport,Target
out={}
for backend,spec in cfg['backends'].items():
 runtime=json.loads(pathlib.Path(spec['runtime']['path']).read_bytes());t=Transport(Target(runtime['target']),pathlib.Path(cfg['inventory']),run_id='0'*32)
 r=subprocess.run(t.ssh+['true'],capture_output=True,text=True,timeout=15);out[backend]={'exit':r.returncode,'stderr':r.stderr[:1500]}
print(json.dumps(out))
'''
r=subprocess.run(ssh('pumped-piglet')+['python3 -'],input=CODE,text=True,capture_output=True,timeout=80)
if r.returncode:raise RuntimeError(r.stderr)
Path('/private/tmp/video-piglet-transport-check.json').write_text(r.stdout);print(r.stdout)
