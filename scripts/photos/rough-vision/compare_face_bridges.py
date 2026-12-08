"""Compare the same saved Immich reads through serial, Piglet batch and fleet routes."""
import argparse
import json
import shlex
import subprocess

import query_video_example  # Adds the existing transport directory.
from start_handoff import ssh

COMPARE = r'''
import json,os,pathlib,re,subprocess,sys
p=json.load(sys.stdin)
unit=subprocess.check_output(['systemctl','show','household-video-face-backfill.service','-p','ExecStart'],text=True)
match=re.search(r'/usr/bin/python3 (\S+)/face_backfill.py (\S+)',unit)
if not match:raise ValueError('face_unit_unknown')
python='/var/lib/household-video-daft/venv/bin/python'
code=r"""
import json,pathlib,statistics,sys,time
sys.path.insert(0,sys.argv[1])
from cricket import immich_frames as bridge
def kubectl(name):
 return ['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
         '-n','immich-pilot','exec','-i','deploy/'+name,'--']
bridge.kubectl=kubectl
files=sorted(pathlib.Path(sys.argv[2]).glob('face-backfill/runs/*/*/*/*/faces/*.json'),
             key=lambda path:path.stat().st_mtime,reverse=True)
size=1 if sys.argv[3]=='mac' else 6
for path in files:
 registry=json.loads(path.read_bytes())
 rows=[frame for frame in registry['frames'] if frame['state']=='detected']
 if len(rows)>=size:break
else:raise ValueError('existing_detected_frames_required')
packets=[{'asset':registry['asset'],'owner':registry['owner'],'frame_asset':r['frame_asset']} for r in rows[:size]]
methods={'serial':lambda:[bridge.request(packet) for packet in packets],
         'piglet':lambda:bridge.distribute_requests(packets,('piglet',)),
         'fleet':lambda:bridge.distribute_requests(packets,('piglet','still-fawn','pve'))}
if sys.argv[3]=='mac':
 del methods['serial']
 del methods['fleet']
 methods['mac']=lambda:bridge.distribute_requests(packets,('mac',))
elif sys.argv[3]=='piglet':
 del methods['fleet']
times={name:[] for name in methods}
expected=None
orders = [list(methods)] if sys.argv[3]=='mac' else [list(methods),list(reversed(methods))]
for order in orders:
 for name in order:
  start=time.perf_counter()
  values=methods[name]()
  times[name].append(time.perf_counter()-start)
  signature=[(value['frame_asset'],value['visibility'],sorted(json.dumps(face,sort_keys=True) for face in value['faces']))
             for value in values]
  if expected is None:expected=signature
  if expected!=signature:raise ValueError('native_readback_changed')
  if name=='fleet' and {value['bridge'] for value in values}!={'piglet','still-fawn','pve'}:
   raise ValueError('not_all_fleet_bridges_executed')
  if name=='mac' and {value['bridge'] for value in values}!={'mac'}:
   raise ValueError('mac_fell_back_to_piglet')
print(json.dumps({'frames_per_trial':len(packets),'same_native_results':True,
                  'seconds':times,'median_seconds':{name:statistics.median(v) for name,v in times.items()}}))
"""
try:result=subprocess.run([python,'-c',code,*match.groups(),p['mode']],capture_output=True,text=True,timeout=52,check=False)
except subprocess.TimeoutExpired:raise ValueError('face_bridge_readback_timed_out') from None
if result.returncode:raise RuntimeError(result.stderr[-1200:])
print(result.stdout)
'''


def main() -> None:
    """Run exact-frame read-only trials without returning private face data."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=['piglet','fleet','mac'],default='fleet')
    args = parser.parse_args()
    try:
        command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3','-c',COMPARE])]
        result = subprocess.run(command,input=json.dumps({'mode':args.mode}),text=True,
                                capture_output=True,check=True,timeout=60)
        print(json.dumps(json.loads(result.stdout),indent=2))
    except subprocess.TimeoutExpired:
        raise SystemExit('Face bridge verification exceeded its read-only time limit.') from None
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'face bridge comparison failed')[-1500:]) from None


if __name__ == '__main__':
    main()
