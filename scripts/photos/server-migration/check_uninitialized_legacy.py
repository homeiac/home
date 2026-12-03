"""Read current proof-only/apply receipts for exact pre-initialization recovery."""
import argparse
import json
from pathlib import Path
from start_handoff import remote

READ=r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);folder=pathlib.Path('/var/lib/household-video/coordinator-v1/relocation/uninitialized-legacy-recovery');out={'observed':time.time()}
for name in ('progress.json','checked.json','applied.json'):
 path=folder/name
 if path.is_file():out[name]=json.loads(path.read_bytes())
out['unit']=subprocess.check_output(['systemctl','show',p['unit'],'-p','ActiveState','-p','MainPID','-p','ExecMainStatus'],text=True)
out['log']=subprocess.check_output(['journalctl','--no-pager','-n','15','-o','cat','-u',p['unit']],text=True,timeout=10)
print(json.dumps(out))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--unit',required=True);args=parser.parse_args()
    value=remote('pumped-piglet',READ,{'unit':args.unit});Path('/private/tmp/video-uninitialized-legacy-status.json').write_text(json.dumps(value,indent=2));print(json.dumps(value))
