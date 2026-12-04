"""Install the serial recovery consumer; optional Macs only supply retained bytes."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

INSTALL = r'''import hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);upgrade=p.pop('upgrade_idle');base=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library');revision=hashlib.sha256(json.dumps(p,sort_keys=True).encode()).hexdigest();code=base/'custody-code'/revision;code.mkdir(parents=True,exist_ok=True)
for name,content in p.items():
 path=code/name
 if path.exists() and path.read_text()!=content:raise ValueError('immutable_code_changed')
 if not path.exists():path.write_text(content)
root=base/'custody';root.mkdir(exist_ok=True)
unit=pathlib.Path('/etc/systemd/system/household-mmaction-custody.service')
text='[Unit]\nDescription=Retained household video custody recovery\nAfter=network-online.target\nWants=network-online.target\n[Service]\nType=simple\nExecStart=/usr/bin/python3 '+str(code/'recover_legacy_inbox.py')+' '+str(root)+'\nRestart=on-failure\nRestartSec=30\nTimeoutStopSec=infinity\nKillMode=process\nNice=15\nStandardOutput=append:'+str(root/'inbox.log')+'\nStandardError=append:'+str(root/'inbox.log')+'\n[Install]\nWantedBy=multi-user.target\n'
if unit.exists() and unit.read_text()!=text:
 def idle():
  active=json.loads((root/'active.json').read_bytes())
  pending=[p for p in root.glob('*/ready.json') if not (p.parent/'indexed.json').exists() and not (p.parent/'held.json').exists()]
  if active.get('stage')!='idle' or pending:raise ValueError('custody_consumer_not_drained')
 if not upgrade:raise ValueError('existing_custody_consumer_requires_drained_upgrade')
 idle();subprocess.run(['systemctl','stop',unit.name],check=True,timeout=20);idle()
 (root/('unit-before-'+str(time.time_ns()))).write_text(unit.read_text())
unit.write_text(text);subprocess.run(['systemctl','daemon-reload'],check=True);subprocess.run(['systemctl','enable','--now',unit.name],check=True)
print(json.dumps({'code':str(code),'root':str(root),'unit':unit.name,'recovery_code_sha256':hashlib.sha256(p['recover_legacy.py'].encode()).hexdigest(),'server_owned':True}))'''

if __name__=='__main__':
    here=Path(__file__).resolve().parent
    result=remote('pumped-piglet',INSTALL,{'upgrade_idle':'--upgrade-idle' in sys.argv,**{n:(here/n).read_text() for n in ('recover_legacy_inbox.py','recover_legacy.py','source_inputs.py','contracts.py')}})
    Path('/private/tmp/mmaction2-evidence/custody-inbox.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
