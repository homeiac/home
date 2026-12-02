"""Install and run the exact guarded cache recovery on the new coordinator."""
import hashlib
import json
from pathlib import Path
from start_handoff import HERE,INSTALL,remote

name='recover_cache_initialization.py';raw=(HERE/name).read_text();pin=hashlib.sha256(raw.encode()).hexdigest()
files=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':{name:raw}})
code=r'''import json,subprocess,sys
p=json.load(sys.stdin);subprocess.run(['systemd-run','--unit=household-video-cache-recover-'+p['pin'][:12],'--collect','--property=Type=exec','--property=TimeoutStopSec=infinity','/usr/bin/env','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site','/usr/bin/python3',p['script']],check=True);print(json.dumps({'recovery_started':p['pin']}))
'''
print(json.dumps(remote('pumped-piglet',code,{'pin':pin,'script':files[name]})))
