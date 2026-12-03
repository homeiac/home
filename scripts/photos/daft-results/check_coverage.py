"""Read durable coverage and service status; optionally export the exact CSV."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote

READ = r'''import hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/evidence-coverage')
out={'observed':time.time(),'unit':subprocess.check_output(['systemctl','show','household-video-evidence-coverage.service','-p','ActiveState','-p','ExecMainStatus'],text=True)}
path=root/'current.json'
if path.is_file():
 raw=path.read_bytes();v=json.loads(raw);pin=hashlib.sha256(raw).hexdigest()
 out.update({k:x for k,x in v.items() if k!='videos'});out['sha256']=pin;out['directory']=str(root/pin)
 out['gaps']=[{k:r[k] for k in ('asset','source','frames','joints','actions')} for r in v['videos'] if any(r[s]['state'] not in ('recorded','recorded_on_mac') for s in ('frames','joints','actions'))]
 out['positive']={s:sum(r[s]['state'] in ('recorded','recorded_on_mac') and r[s].get({'frames':'samples','joints':'supported_poses','actions':'candidates'}[s],0)>0 for r in v['videos']) for s in ('frames','joints','actions')}
 out['totals']={'frame_samples':sum(r['frames']['samples'] for r in v['videos']),'joint_observations':sum(r['joints']['observations'] for r in v['videos']),'supported_poses':sum(r['joints']['supported_poses'] for r in v['videos']),'action_candidates':sum(r['actions']['candidates'] for r in v['videos'])}
 if p.get('csv'):out['csv']=(root/pin/'videos.csv').read_text()
out['journal']=subprocess.check_output(['journalctl','-u','household-video-evidence-coverage.service','-n','15','--no-pager'],text=True)
checks=root/'daft-checks'
if checks.is_dir():
 paths=sorted(checks.glob('*.json'))
 if paths:out['daft']=json.loads(paths[-1].read_bytes())
proofs=sorted((root.parent/'coverage-proof-releases').glob('*/proof.log'))
if proofs:out['daft_log_tail']=max(proofs,key=lambda f:f.stat().st_mtime_ns).read_text()[-2500:]
print(json.dumps(out))'''

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--csv', type=Path)
    args = parser.parse_args()
    data = remote('pumped-piglet', READ, {'csv': bool(args.csv)})
    if args.csv:
        args.csv.write_text(data.pop('csv', ''))
    Path('/private/tmp/video-coverage-current.json').write_text(json.dumps(data, indent=2))
    print(json.dumps({k: v for k, v in data.items() if k not in ('gaps',)}))
