"""Copy the installed native adopter code for review without modifying services."""
import json
from pathlib import Path
from start_handoff import remote

READ=r'''import hashlib,json,pathlib,subprocess
s=pathlib.Path('/var/lib/household-video/coordinator-v1');p=s/'adopter.py';raw=p.read_bytes()
out={'source':raw.decode(),'sha256':hashlib.sha256(raw).hexdigest(),'units':{}}
for unit in ('household-video-adopter.service','household-video-mac-dispatch.service'):
 out['units'][unit]=subprocess.check_output(['systemctl','show',unit,'-p','ExecStart','-p','MainPID','-p','KillMode','-p','TimeoutStopUSec'],text=True)
print(json.dumps(out))'''

if __name__=='__main__':
    value=remote('pumped-piglet',READ,{})
    path=Path('/private/tmp/video-native-adopter.py');path.write_text(value.pop('source'))
    print(json.dumps(value|{'source_path':str(path)}))
