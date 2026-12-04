"""Read new campaign service and durable error receipts without changing workers."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
READ=r'''
import json,pathlib,subprocess,sys
p=json.load(sys.stdin);root=pathlib.Path(p['root']);errors=sorted((root/'errors').glob('*.json'))[-4:]
print(json.dumps({'service':subprocess.check_output(['systemctl','show','household-video-rough','-p','ActiveState','-p','SubState','-p','MainPID','-p','CPUUsageNSec','-p','MemoryCurrent'],text=True),
'prepared_source_packets':len(list((root/'sources').glob('*/*.json'))),
'status':json.loads((root/'status.json').read_bytes()) if (root/'status.json').exists() else None,
'errors':[json.loads(e.read_bytes()) for e in errors]}))
'''
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);a=p.parse_args();config=json.loads(a.config.read_bytes())
    print(json.dumps(remote('pumped-piglet',READ,{'root':config['server_root']}),indent=2))
