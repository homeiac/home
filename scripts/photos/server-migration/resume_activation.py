"""Resume destination activation after an explicit, preserved preflight failure."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
from start_handoff import HERE, INSTALL, remote, ssh

def main():
    # Recheck the old host's actual fence before issuing any destination activation.
    code="import json,pathlib,subprocess;assert pathlib.Path('/etc/household-video/coordinator-relocated').exists();assert all(subprocess.check_output(['systemctl','show','household-video-'+n+'.service','-p','MainPID','--value'],text=True).strip()=='0' for n in ['chunks','adopter','mac-dispatch','source','index']);print(json.dumps({'source_closed':True}))"
    subprocess.run(ssh('still-fawn')+[shlex.join(['/usr/bin/python3','-c',code])],check=True,capture_output=True,text=True)
    files={name:(HERE/name).read_text() for name in ('activate_destination.py','controller.py','local_transport.py')}
    bundle=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    target=remote('pumped-piglet',INSTALL,{'bundle':bundle,'files':files})
    code=r'''import json,subprocess,sys
p=json.load(sys.stdin);subprocess.run(['systemd-run','--unit=household-video-relocate-activate-'+p['bundle'][:12],'--collect','--property=Type=exec','--property=TimeoutStopSec=infinity','/usr/bin/python3',p['activation'],'--controller',p['controller']],check=True);print(json.dumps({'activation_requested':p['bundle']}))
'''
    result=remote('pumped-piglet',code,{'bundle':bundle,'activation':target['activate_destination.py'],'controller':target['controller.py']})
    Path('/private/tmp/video-relocation-activation-retry.json').write_text(json.dumps(result));print(json.dumps(result))

if __name__=='__main__':main()
