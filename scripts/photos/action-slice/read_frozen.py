"""Read one retained dataset, with an optional bounded case view, from Piglet."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
READ=r'''import json,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/action-slice/datasets')
f=pathlib.Path(p['dataset'])
if f.parent!=root or f.suffix!='.json':raise ValueError('dataset_scope')
print(f.read_text())'''
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('dataset');parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
 data=remote('pumped-piglet',READ,{'dataset':args.dataset});args.output.write_text(json.dumps(data,indent=2))
 print(json.dumps({'sha256':data['sha256'],'cases':len(data['cases']),'inventory':data['inventory']}))
