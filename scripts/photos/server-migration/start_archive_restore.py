"""Resume Piglet-owned archive verification after a positively ended copy."""
import hashlib
import json
from pathlib import Path
from start_handoff import HERE,INSTALL,remote

if __name__=='__main__':
    receipt=json.loads(Path('/private/tmp/video-historical-index-copy.json').read_bytes())
    source=(HERE/'restore_archive.py').read_text();files={'restore_archive.py':source}
    bundle=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    installed=remote('pumped-piglet',INSTALL,{'bundle':bundle,'files':files})
    code="import json,pathlib,subprocess,sys;p=json.load(sys.stdin);assert subprocess.run(['systemctl','is-active','--quiet',p['previous']]).returncode!=0;unit='household-video-restore-archive-'+p['bundle'][:12];subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=StandardOutput=append:'+p['target']+'/verify.log','--property=StandardError=append:'+p['target']+'/verify.log','/usr/bin/env','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site','/usr/bin/python3',p['script'],p['target']+'/inventory.json',pathlib.Path(p['target']).name],check=True);print(json.dumps({'unit':unit}))"
    print(json.dumps(remote('pumped-piglet',code,{'target':receipt['target'],'previous':receipt['unit'],'bundle':bundle,'script':installed['restore_archive.py']})))
