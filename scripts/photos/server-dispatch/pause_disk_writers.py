"""Pause source/index disk writers on the degraded host; never signal models."""
import json
import argparse
from pathlib import Path
import re
import shlex
import subprocess

CODE=r'''import json,pathlib,subprocess,time
units=['household-video-index.service','household-video-source.service','household-video-source-recovery.service','household-video-source-recovery.timer']
root=pathlib.Path('/etc/household-video');root.mkdir(exist_ok=True)
receipt={'observed':time.time(),'reason':'user_requested_no_video_io_on_degraded_still_fawn','units':{}}
for unit in units:
 receipt['units'][unit]=subprocess.check_output(['systemctl','show',unit,'-p','ActiveState','-p','MainPID','-p','KillMode','-p','TimeoutStopUSec'],text=True)
 if unit in units[:2] and ('KillMode=process' not in receipt['units'][unit] or 'TimeoutStopUSec=infinity' not in receipt['units'][unit]):raise ValueError('unsupported_graceful_stop:'+unit)
marker=root/'disk-writers-paused';marker.write_text(json.dumps(receipt))
for unit in units:
 d=pathlib.Path('/etc/systemd/system')/(unit+'.d');d.mkdir(exist_ok=True)
 p=d/'90-disk-io-pause.conf';p.write_text('[Unit]\nConditionPathExists=!'+str(marker)+'\n')
subprocess.run(['systemctl','daemon-reload'],check=True)
# Stop the timer first; normal source/index handlers finish their owned boundary.
subprocess.run(['systemctl','stop','household-video-source-recovery.timer'],check=True)
subprocess.run(['systemctl','stop','--no-block',*units[:3]],check=True)
receipt['requested']=time.time();receipt['model_units_signalled']=[]
print(json.dumps(receipt))
'''
repo=Path(__file__).resolve().parents[3];inventory=(repo/'proxmox/inventory.txt').read_text();address=re.search(r'^([0-9.]+)\s+# still-fawn\s*$',inventory,re.M).group(1)
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--status',action='store_true');args=parser.parse_args()
if args.status:
 CODE="import json,subprocess;print(json.dumps({u:subprocess.check_output(['systemctl','show',u,'-p','ActiveState','-p','MainPID'],text=True) for u in ['household-video-index.service','household-video-source.service','household-video-source-recovery.timer','household-video-chunks.service','household-video-adopter.service']}))"
cmd=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=still-fawn.maas','root@still-fawn.maas',shlex.join(['/usr/bin/python3','-c',CODE])]
r=subprocess.run(cmd,text=True,capture_output=True,check=True,timeout=40);Path('/private/tmp/video-disk-writers-'+('status' if args.status else 'pause')+'.json').write_text(r.stdout);print(r.stdout)
