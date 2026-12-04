"""Inspect the exact server-owned action runtime or run with private logs redacted."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path(p['root']);base=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library')
if not root.is_relative_to(base):raise ValueError('scope')
out={'observed':time.time()}
for name in ('run.log','install.log','result.json','identity.json','progress.json','error.json','driver.log','inference.log','input-receipt.json','gpu.jsonl','bootstrap.log','library.log','repair.log','metrics.json','metrics-error.json','active.json','readback.json'):
 f=root/name
 if f.is_file():out[name]=json.loads(f.read_bytes()) if name.endswith('.json') else f.read_text()[-3500:]
out['service']=subprocess.run(['systemctl','show',p.get('unit',p.get('bootstrap_unit','household-mmaction-library.service')),'-p','ActiveState','-p','SubState','-p','ExecMainStatus'],capture_output=True,text=True).stdout
unit=p.get('unit',p.get('bootstrap_unit','household-mmaction-library.service'))
pid=subprocess.check_output(['systemctl','show',unit,'-p','MainPID','--value'],text=True).strip()
if pid!='0':
 proc=pathlib.Path('/proc')/pid
 out['process_io']=(proc/'io').read_text() if (proc/'io').exists() else ''
 out['children']=[]
 for child in pathlib.Path('/proc').glob('[0-9]*'):
  try:
   if child.joinpath('stat').read_text().split()[3]==pid:out['children'].append({'pid':child.name,'command':child.joinpath('comm').read_text().strip(),'io':child.joinpath('io').read_text()})
  except OSError:pass
if 'bootstrap_unit' in p:
 out['persistent_services']=subprocess.run(['systemctl','show','household-mmaction-library.service','household-mmaction-metrics.service','-p','Id','-p','ActiveState','-p','SubState','-p','ExecMainStatus'],capture_output=True,text=True).stdout
print(json.dumps(out))'''

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--receipt', type=Path, default=Path('/private/tmp/mmaction2-evidence/runtime-start.json'))
    args = parser.parse_args()
    result = remote('pumped-piglet', READ, json.loads(args.receipt.read_bytes()))
    Path('/private/tmp/mmaction2-evidence/last-status.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
