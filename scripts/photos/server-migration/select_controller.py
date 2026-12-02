"""Select only the qualified coordinator script; preserve every model and config."""
import hashlib
import json
from start_handoff import HERE,INSTALL,remote

CODE=r'''import hashlib,json,pathlib,re,subprocess,sys,time
p=json.load(sys.stdin);s=pathlib.Path('/var/lib/household-video/coordinator-v1');raw=pathlib.Path(p['script']).read_bytes()
if hashlib.sha256(raw).hexdigest()!=p['sha256']:raise ValueError('controller_pin')
target=s/'controller-releases'/p['sha256']/'controller.py';target.parent.mkdir(parents=True,exist_ok=True)
if target.exists() and target.read_bytes()!=raw:raise ValueError('immutable_controller_changed')
target.write_bytes(raw);cfg=s/'provider-config.json';before=cfg.read_bytes();unit=pathlib.Path('/etc/systemd/system/household-video-chunks.service');old=unit.read_text()
props=subprocess.check_output(['systemctl','show',unit.name,'-p','KillMode','-p','TimeoutStopUSec'],text=True)
if 'KillMode=process' not in props or 'TimeoutStopUSec=infinity' not in props:raise ValueError('controller_stop_contract')
new,n=re.subn(r'/var/lib/household-video/coordinator-v1/controller-releases/[a-f0-9]{64}/controller.py',str(target),old)
if n!=1:raise ValueError('controller_unit_shape')
subprocess.run(['systemctl','stop',unit.name],check=True)
try:
 if cfg.read_bytes()!=before:raise ValueError('configuration_drift')
 check=subprocess.run(['/usr/bin/env','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site','/usr/bin/python3',str(target),'--config',str(cfg),'--check'],capture_output=True,text=True)
 (target.parent/'preflight.log').write_text(check.stdout+check.stderr)
 if check.returncode:raise ValueError('controller_preflight_failed')
 (target.parent/'previous-unit.service').write_text(old)
 temp=unit.with_suffix('.tmp');temp.write_text(new);temp.replace(unit);subprocess.run(['systemctl','daemon-reload'],check=True)
finally:subprocess.run(['systemctl','start',unit.name],check=True)
result={'observed':time.time(),'sha256':p['sha256'],'config_unchanged':cfg.read_bytes()==before,'model_signals':0};(target.parent/'selected.json').write_text(json.dumps(result));print(json.dumps(result))
'''

if __name__=='__main__':
    files={'controller.py':(HERE/'controller.py').read_text(),'select.py':CODE}
    pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest();paths=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':files})
    launch="import json,pathlib,subprocess,sys;p=json.load(sys.stdin);packet=pathlib.Path(p['script']).with_name('packet.json');packet.write_text(json.dumps(p));unit='household-video-controller-'+p['sha256'][:12];subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=StandardInput=file:'+str(packet),'/usr/bin/python3',p['select']],check=True);print(json.dumps({'unit':unit}))"
    print(json.dumps(remote('pumped-piglet',launch,{'script':paths['controller.py'],'select':paths['select.py'],'sha256':hashlib.sha256(files['controller.py'].encode()).hexdigest()})))
