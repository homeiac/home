"""Finite Mac file-transfer worker; Piglet owns verification and index recovery."""
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
from start_handoff import HERE,INSTALL,remote,ssh

def main():
    inventory=Path('/private/tmp/video-historical-index-inventory.json');raw=inventory.read_bytes();value=json.loads(raw)
    if value['missing'] or value['invalid']:raise ValueError('archive_incomplete')
    pin=hashlib.sha256(raw).hexdigest();root=Path(value['catalog']['runtime'])
    paths=[]
    for name in value['files']:
        path=Path(name)
        if not path.is_relative_to(root) or path.resolve()!=path:raise ValueError('source_path_scope')
        paths.append(name.lstrip('/').encode()+b'\0')
    listing=Path('/private/tmp/video-historical-index-files.nul');listing.write_bytes(b''.join(paths))
    target='/var/lib/household-video/coordinator-v1/relocation/historical-index/'+pin
    prepare="import json,pathlib,shutil,sys;p=json.load(sys.stdin);r=pathlib.Path(p['target']);r.mkdir(parents=True,exist_ok=True);free=shutil.disk_usage(p['runtime']).free;assert free>p['bytes'];print(json.dumps({'free':free}))"
    print(json.dumps(remote('pumped-piglet',prepare,{'target':target,'runtime':str(root),'bytes':sum(v['bytes'] for v in value['files'].values())})),flush=True)
    upload="import hashlib,pathlib,shutil,sys;p=pathlib.Path(sys.argv[1]);tmp=p.with_suffix('.tmp');f=tmp.open('wb');shutil.copyfileobj(sys.stdin.buffer,f);f.close();assert hashlib.sha256(tmp.read_bytes()).hexdigest()==sys.argv[2];tmp.replace(p)"
    subprocess.run(ssh('pumped-piglet')+[shlex.join(['/usr/bin/python3','-c',upload,target+'/inventory.json',pin])],input=raw,check=True)
    files={'restore_archive.py':(HERE/'restore_archive.py').read_text()};bundle=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    installed=remote('pumped-piglet',INSTALL,{'bundle':bundle,'files':files})
    # Never overwrite an existing server file or copy a live database. Only
    # immutable descriptor/delta/evidence/frame paths from canonical pins.
    subprocess.run(['/usr/bin/rsync','-rtR','--ignore-existing','--from0','--files-from='+str(listing),
                    '--rsync-path=umask 077 && rsync','-e',shlex.join(ssh('pumped-piglet')[:-1]),'/',ssh('pumped-piglet')[-1]+':/'],check=True)
    launch="import json,subprocess,sys;p=json.load(sys.stdin);unit='household-video-restore-archive-'+p['pin'][:12];subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=StandardOutput=append:'+p['target']+'/verify.log','--property=StandardError=append:'+p['target']+'/verify.log','/usr/bin/env','PYTHONPATH=/var/tmp/photo-geometry-20261129-v1/bundle/site','/usr/bin/python3',p['script'],p['target']+'/inventory.json',p['pin']],check=True);print(json.dumps({'unit':unit,'target':p['target']}))"
    result=remote('pumped-piglet',launch,{'pin':pin,'target':target,'script':installed['restore_archive.py']})
    Path('/private/tmp/video-historical-index-copy.json').write_text(json.dumps(result));print(json.dumps(result),flush=True)

if __name__=='__main__':main()
