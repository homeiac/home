"""Drain only an unstarted action source and repair its private runtime."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

START = r'''import json,pathlib,subprocess,sys,time,shutil
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/library');active=json.loads((root/'active.json').read_bytes())
if active.get('run') and (pathlib.Path(active['run'])/'execution.json').exists():raise ValueError('model_dispatch_exists_do_not_stop')
subprocess.run(['systemctl','stop','household-mmaction-library.service'],check=True,timeout=20)
fresh=json.loads((root/'active.json').read_bytes())
for candidate in (active,fresh):
 if candidate.get('run') and (pathlib.Path(candidate['run'])/'execution.json').exists():raise ValueError('dispatch_raced_stop_requires_reconciliation')
# An interrupted prior source is also a dependency; never alter its runtime while
# a remotely dispatched model could still be alive after its client disconnected.
for execution in (root/'runs').glob('*/execution.json'):
 if not (execution.parent/'result.json').exists():raise ValueError('unreconciled_remote_execution')
code=root.parent/'repairs'/str(time.time_ns())/'code';shutil.copytree(p['code'],code);(code/'repair_runtime.py').write_text(p['repair'])
script=root/'repair-and-resume.py'
script.write_text('import pathlib,sys,subprocess\nsys.path.insert(0,'+repr(str(code))+')\nfrom repair_runtime import repair\nprint(repair(pathlib.Path('+repr(str(root.parent/'standalone-runtime'))+')),flush=True)\nsubprocess.run(["systemctl","start","household-mmaction-library.service"],check=True)\n')
unit='household-mmaction-repair-'+str(time.time_ns())
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Nice=10','--property=StandardOutput=append:'+str(root/'repair.log'),'--property=StandardError=append:'+str(root/'repair.log'),'/usr/bin/python3',str(script)],check=True)
print(json.dumps({'root':str(root),'unit':unit,'native_queue_mutations':0,'stopped_before_model_dispatch':True}))'''

if __name__ == '__main__':
    latest = json.loads(Path('/private/tmp/mmaction2-evidence/library-staged.json').read_bytes())
    result = remote('pumped-piglet', START, {'code': latest['code'], 'repair': Path(__file__).with_name('repair_runtime.py').read_text()})
    Path('/private/tmp/mmaction2-evidence/repair-start.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
