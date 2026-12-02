"""Install the tested same-host transport adapter on the Piglet coordinator."""
import hashlib
import json
from start_handoff import HERE,INSTALL,remote
files={name:(HERE/name).read_text() for name in ('activate_destination.py','controller.py','local_transport.py','upgrade_local_transport.py')}
pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest();installed=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':files})
code=r'''import json,subprocess,sys
p=json.load(sys.stdin);subprocess.run(['systemd-run','--unit=household-video-local-route-'+p['pin'][:12],'--collect','--property=Type=exec','--property=TimeoutStopSec=infinity','/usr/bin/env','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site','/usr/bin/python3',p['script']],check=True);print(json.dumps({'unit':'household-video-local-route-'+p['pin'][:12]}))
'''
print(json.dumps(remote('pumped-piglet',code,{'pin':pin,'script':installed['upgrade_local_transport.py']})))
