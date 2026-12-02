"""Install a boot-persistent server maintenance timer for closed SQLite failures."""
import base64,hashlib,json,shlex,subprocess
from pathlib import Path
raw=Path('/bundle/recover.py').read_bytes();pin=hashlib.sha256(raw).hexdigest()
remote=r'''import hashlib,json,pathlib,subprocess,sys
if not pathlib.Path('/var/lib/household-video/coordinator-v1/RELOCATED_ACTIVE').exists():
 print(json.dumps({'state':'waiting_for_coordinator_handoff','services_changed':False}));sys.exit(0)
if pathlib.Path('/etc/household-video/disk-writers-paused').exists():
 print(json.dumps({'state':'paused','reason':'degraded_host_disk','services_changed':False}));sys.exit(0)
x=json.load(sys.stdin);data=x['source'].encode();assert hashlib.sha256(data).hexdigest()==x['pin']
s=pathlib.Path('/var/lib/household-video/coordinator-v1');p=s/'recovery-releases'/x['pin']/'recover.py';p.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
if p.exists():assert p.read_bytes()==data
else:p.write_bytes(data);p.chmod(0o600)
subprocess.run(['/usr/bin/python3',str(p)],check=True)
unit='[Unit]\nDescription=Recover positively closed household source SQLite failures\nAfter=network-online.target household-video-source.service\n[Service]\nType=oneshot\nUser=root\nUMask=0077\nTimeoutStartSec=infinity\nExecStart=/usr/bin/python3 '+str(p)+' --apply\n'
timer='[Unit]\nDescription=Reconcile native household source retries\n[Timer]\nOnBootSec=30s\nOnUnitInactiveSec=5min\nAccuracySec=15s\n[Install]\nWantedBy=timers.target\n'
for name,body in [('household-video-source-recovery.service',unit),('household-video-source-recovery.timer',timer)]:
 target=pathlib.Path('/etc/systemd/system')/name
 if not target.exists() or target.read_text()!=body:
  if target.exists():(s/(name+'.before-'+x['pin'])).write_bytes(target.read_bytes())
  tmp=target.with_suffix('.tmp');tmp.write_text(body);tmp.replace(target)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','--now','household-video-source-recovery.timer'],check=True)
subprocess.run(['systemctl','start','--no-block','household-video-source-recovery.service'],check=True)
print(json.dumps({'installed':x['pin'],'timer_enabled':True}))
'''
subprocess.run(['ssh','-i','/work/id_ed25519','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=/hostkeys/known_hosts','root@pumped-piglet.maas','python3 -c '+shlex.quote(remote)],input=json.dumps({'source':raw.decode(),'pin':pin}),text=True,check=True)
