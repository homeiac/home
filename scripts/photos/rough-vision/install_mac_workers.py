"""Supervise optional Mac Daft workers; all task/retry authority stays on Piglet.

LaunchAgents survive chat closure. This is not proof of login-free host reboot recovery.
"""
import argparse
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import time
from rollout_io import seal,pin
from rollout_contract import encoded

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--kind',choices=['prepare','enrich','video'],action='append',required=True);p.add_argument('--slot',type=int,default=1);a=p.parse_args()
 if not 1<=a.slot<=40:raise ValueError('worker_slot_range')
 config_path=a.config.resolve();config=json.loads(config_path.read_bytes());release=config_path.parent
 for name,sha in config['code_files'].items():
  if pin(release/name)!=sha:raise ValueError('frozen_release_changed')
 runtime=Path(config['mps_runtime']);state=Path(config['worker_root']);overlay=runtime.parent/'rough-vision/rollout/otel-site'
 cli=shutil.which('codex')
 if not cli:raise ValueError('existing_cli_required')
 for kind in a.kind:
  owner='rough-mac-'+kind+'-'+str(a.slot);label='com.panderosystems.video-rough-'+kind+('' if a.slot==1 else '-'+str(a.slot))
  root=state/owner;root.mkdir(parents=True,exist_ok=True)
  args=[str(runtime/'venv/bin/python'),str(release/'rollout_worker.py'),'--config',str(config_path),'--kind',kind,'--owner',owner]
  value={'Label':label,'ProgramArguments':args,'WorkingDirectory':str(release),'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':15,
   'EnvironmentVariables':{'PYTHONPATH':str(overlay),'PATH':str(Path(cli).parent)+':/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'},
   'StandardOutPath':str(root/'service.stdout.log'),'StandardErrorPath':str(root/'service.stderr.log'),'Nice':10}
  raw=plistlib.dumps(value);path=Path.home()/'Library/LaunchAgents'/(label+'.plist')
  domain=f'gui/{os.getuid()}';existing=subprocess.run(['launchctl','print',domain+'/'+label],capture_output=True,text=True)
  if existing.returncode==0:
   if not path.exists() or path.read_bytes()!=raw:raise ValueError('active_worker_upgrade_requires_drain')
  else:
   path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw);path.chmod(0o600)
   subprocess.run(['launchctl','bootstrap',domain,str(path)],check=True)
  status=subprocess.check_output(['launchctl','print',domain+'/'+label],text=True)
  receipt={'label':label,'owner':owner,'kind':kind,'config_sha256':pin(config_path),'plist_sha256':pin(path),'observed':time.time(),
   'service_loaded':True,'pid':re.search(r'\bpid = (\d+)',status).group(1) if re.search(r'\bpid = (\d+)',status) else None,
   'chat_independent_supervisor':True,'reboot_without_login_verified':False,'protected_workers_changed':0}
  seal(root/'service-receipts'/f'{time.time_ns()}.json',encoded(receipt));print(json.dumps(receipt))
