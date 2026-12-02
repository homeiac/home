"""Start finite Piglet-owned legacy claim proof/recovery with immutable scripts."""
import hashlib
import json
from pathlib import Path
import sys
from start_handoff import HERE,INSTALL,remote

CODE=r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);mode='apply' if p['apply'] else 'check';unit='household-video-legacy-'+p['bundle'][:12]+'-'+mode
if subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0:raise ValueError('legacy_recovery_already_running')
folder=pathlib.Path('/var/lib/household-video/coordinator-v1/relocation/legacy-claim-recovery');folder.mkdir(parents=True,exist_ok=True)
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=StandardOutput=append:'+str(folder/(mode+'.log')),'--property=StandardError=append:'+str(folder/(mode+'.log')),'/usr/bin/env','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site','/usr/bin/python3',p['script'],*(['--apply'] if p['apply'] else [])],check=True)
print(json.dumps({'observed':time.time(),'unit':unit,'mode':mode,'script':p['script']}))
'''
if __name__=='__main__':
    files={'recover_legacy_claims.py':(HERE/'recover_legacy_claims.py').read_text()}
    bundle=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    installed=remote('pumped-piglet',INSTALL,{'bundle':bundle,'files':files})
    result=remote('pumped-piglet',CODE,{'script':installed['recover_legacy_claims.py'],'bundle':bundle,'apply':'--apply' in sys.argv})
    Path('/private/tmp/video-legacy-recovery-start.json').write_text(json.dumps(result));print(json.dumps(result))
