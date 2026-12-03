"""Read the server-owned legacy check/apply receipt without starting recovery."""
import json
import argparse
from pathlib import Path
from start_handoff import remote

READ=r'''import json,pathlib,re,subprocess,sys,time
p=json.load(sys.stdin)
if 'folder' not in p:
 folder=pathlib.Path('/var/lib/household-video/coordinator-v1/relocation/legacy-claim-recovery');out={'observed':time.time()}
 out['unit']=subprocess.check_output(['systemctl','show',p['unit'],'-p','ActiveState','-p','MainPID','-p','ExecMainStatus'],text=True)
 for name in ('progress.json','result-checked.json','result-applied.json'):
  path=folder/name
  if path.exists():
   v=json.loads(path.read_bytes());rows=v['results'];out[name]={'observed':v['observed'],'apply':v['apply'],'checked':len(rows),'verified':sum(r['state']=='verified' for r in rows),'released':sum(r['applied'] for r in rows),'held':[{'asset':r['asset'],'error':r['error']} for r in rows if r['state']=='held']}
 if p['mode'] not in ('check','apply'):raise ValueError('legacy_mode')
 path=folder/(p['mode']+'.log')
 if path.exists():out['log']=path.read_text()[-2000:]
 print(json.dumps(out));sys.exit(0)
folder=pathlib.Path(p['folder'])
if folder.resolve()!=folder or not re.fullmatch(r'run-[0-9a-f]{64}-(check|apply)',folder.name) or folder.parent!=pathlib.Path('/var/lib/household-video/coordinator-v1/relocation/legacy-claim-recovery'):raise ValueError('legacy_receipt_scope')
unit=subprocess.check_output(['systemctl','show',p['unit'],'-p','ActiveState','-p','SubState','-p','ExecMainStatus'],text=True)
out={'unit':unit,'tail':(folder/'run.log').read_text()[-5000:]}
path=folder/'result.json'
if path.exists():
 v=json.loads(path.read_bytes());out['result']={'observed':v['observed'],'apply':v['apply'],
  'verified':sum(r['state']=='verified' for r in v['results']),'released':sum(bool(r.get('applied')) for r in v['results']),
  'held':[{'asset':r['asset'],'error':r.get('error')} for r in v['results'] if r['state']=='held'],
  'metadata_cleanup':v.get('metadata_cleanup'),'model_signals':v['model_signals']}
print(json.dumps(out))'''
CODE=READ

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--receipt',type=Path);args=parser.parse_args()
    source=args.receipt or (Path('/private/tmp/video-legacy-recovery-selected.json') if Path('/private/tmp/video-legacy-recovery-selected.json').exists() else Path('/private/tmp/video-legacy-recovery-start.json'))
    selected=json.loads(source.read_bytes())
    result=remote('pumped-piglet',READ,selected)
    Path('/private/tmp/video-legacy-recovery-status.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
