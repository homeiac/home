"""Yield only the measured archival rsync receivers to existing production I/O."""
import json
from pathlib import Path
from start_handoff import remote

CODE=r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);changed=[]
for row in p['receivers']:
 proc=pathlib.Path('/proc')/row['pid']
 if not proc.exists():continue
 stat=(proc/'stat').read_text()
 if stat.split()[21]!=row['stat'].split()[21]:raise ValueError('receiver_pid_reused')
 command=(proc/'cmdline').read_bytes().split(b'\0')
 if (proc/'comm').read_text().strip()!='rsync' or any(x not in command for x in (b'--server',b'--ignore-existing',b'--relative')):raise ValueError('not_archival_receiver')
 subprocess.run(['ionice','-c','3','-p',row['pid']],check=True)
 changed.append({'pid':row['pid'],'start':stat.split()[21],'priority':subprocess.check_output(['ionice','-p',row['pid']],text=True).strip()})
print(json.dumps({'observed':time.time(),'changed':changed,'production_changes':0}))
'''
if __name__=='__main__':
    value=json.loads(Path('/private/tmp/video-archive-copy-progress.json').read_bytes())
    result=remote('pumped-piglet',CODE,value)
    Path('/private/tmp/video-archive-copy-priority.json').write_text(json.dumps(result));print(json.dumps(result))
