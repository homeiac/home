"""Read the finite archive transfer and Piglet-owned verification progress."""
import json
from pathlib import Path
import subprocess
from start_handoff import remote

CODE=r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin)
root=pathlib.Path('/var/lib/household-video/coordinator-v1/relocation/historical-index');out={'observed':time.time(),'restores':[],'receivers':[]}
if p.get('unit'):
 out['verifier']=subprocess.check_output(['systemctl','show',p['unit'],'-p','ActiveState','-p','SubState','-p','MainPID','-p','ExecMainStatus'],text=True)
for d in root.iterdir():
 row={'folder':d.name}
 for name in ('progress.json','result.json'):
  p=d/name
  if p.exists():
   v=json.loads(p.read_bytes());row[name]={k:(len(x) if isinstance(x,list) else x) for k,x in v.items() if k!='metadata_cleanup'}
 log=d/'verify.log'
 if log.exists():row['log']=log.read_text()[-2500:]
 out['restores'].append(row)
for proc in pathlib.Path('/proc').iterdir():
 if not proc.name.isdigit():continue
 try:
  if (proc/'comm').read_text().strip()!='rsync':continue
  out['receivers'].append({'pid':proc.name,'io':(proc/'io').read_text(),'wchan':(proc/'wchan').read_text(),'stat':(proc/'stat').read_text()})
 except (FileNotFoundError,ProcessLookupError,PermissionError):pass
print(json.dumps(out))
'''
if __name__=='__main__':
    receipt=Path('/private/tmp/video-historical-index-copy.json')
    out=remote('pumped-piglet',CODE,json.loads(receipt.read_bytes()) if receipt.exists() else {})
    out['local']=subprocess.run(['pgrep','-fl','copy_archive.py|/usr/bin/rsync'],capture_output=True,text=True).stdout
    Path('/private/tmp/video-archive-copy-progress.json').write_text(json.dumps(out))
    print(json.dumps(out))
