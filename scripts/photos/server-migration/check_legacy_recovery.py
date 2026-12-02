"""Read finite server-owned legacy recovery receipts without changing claims."""
import json
from pathlib import Path
from start_handoff import remote
CODE=r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);folder=pathlib.Path('/var/lib/household-video/coordinator-v1/relocation/legacy-claim-recovery');out={'observed':time.time()}
out['unit']=subprocess.check_output(['systemctl','show',p['unit'],'-p','ActiveState','-p','MainPID','-p','ExecMainStatus'],text=True)
for name in ('progress.json','result-checked.json','result-applied.json'):
 path=folder/name
 if path.exists():
  v=json.loads(path.read_bytes());rows=v['results'];out[name]={'observed':v['observed'],'apply':v['apply'],'checked':len(rows),'verified':sum(r['state']=='verified' for r in rows),'released':sum(r['applied'] for r in rows),'held':[{'asset':r['asset'],'error':r['error']} for r in rows if r['state']=='held']}
path=folder/(p['mode']+'.log')
if path.exists():out['log']=path.read_text()[-2000:]
print(json.dumps(out))
'''
if __name__=='__main__':
    packet=json.loads(Path('/private/tmp/video-legacy-recovery-start.json').read_bytes())
    result=remote('pumped-piglet',CODE,packet);Path('/private/tmp/video-legacy-recovery-status.json').write_text(json.dumps(result));print(json.dumps(result))
