"""Stop only the private profiling job after its dependency fixture failed."""
import json
from pathlib import Path
from start_handoff import remote
CODE=r'''import json,pathlib,subprocess,sys
p=json.load(sys.stdin);unit=p['unit']
if not unit.startswith('household-video-index-profile-'):raise ValueError('not_private_profile')
command=subprocess.check_output(['systemctl','show',unit,'-p','ExecStart','--value'],text=True)
if '/root/household-video-relocation/releases/' not in command or '/profile_index.py' not in command:raise ValueError('profile_command_changed')
subprocess.run(['systemctl','stop',unit],check=True)
baseline=pathlib.Path('/var/lib/household-video/coordinator-v1/diagnostics/index-cost/1796268434897353232/profile.json')
print(json.dumps({'stopped':unit,'baseline':json.loads(baseline.read_bytes())}))'''
if __name__=='__main__':
    result=remote('pumped-piglet',CODE,json.loads(Path('/private/tmp/video-index-profile-start.json').read_bytes()))
    Path('/private/tmp/video-index-baseline.json').write_text(json.dumps(result['baseline']))
    Path('/private/tmp/video-index-profile-stopped.json').write_text(json.dumps(result));print(json.dumps(result))
