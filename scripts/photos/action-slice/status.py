"""Read a server-owned action slice's retained results/logs without changing it."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''import json,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path(p['root'])
if not root.is_relative_to('/var/lib/household-video/coordinator-v1') or 'action-slice' not in str(root):raise ValueError('scope')
out={'root':str(root),'files':{}}
for name in ('run.log','stderr.log','progress.json','result.json','evaluation.json','qualification.json'):
 f=root/name
 if f.is_file():
  text=f.read_text();out['files'][name]=json.loads(text) if name.endswith('.json') else text[-6000:]
print(json.dumps(out))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--receipt',type=Path,default=Path('/private/tmp/action-slice-model-probe-start.json'));args=parser.parse_args()
    packet=json.loads(args.receipt.read_bytes());result=remote('pumped-piglet',READ,packet)
    Path('/private/tmp/action-slice-last-status.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
