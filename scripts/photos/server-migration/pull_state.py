"""Piglet-owned, restartable staging copy. Never activates queue writers."""
import argparse
import json
from pathlib import Path
import subprocess
import time

R=Path('/Users/kumagopa/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-30/temporal-runtime-001')
CONTROL=Path('/var/lib/household-video')
STATE=Path('/root/household-video-relocation')

def run(argv):
    subprocess.run(argv,check=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--source-address',required=True);args=p.parse_args()
    STATE.mkdir(mode=0o700,exist_ok=True)
    def status(phase,**values):
        target=STATE/'stage-status.json';temp=target.with_suffix('.tmp');temp.write_text(json.dumps({'observed':time.time(),'phase':phase,**values}));temp.replace(target)
    if (CONTROL/'coordinator-v1/RELOCATED_ACTIVE').exists():raise RuntimeError('destination_already_active')
    ssh=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile='+str(STATE/'known_hosts'),'-o','HostName='+args.source_address,'-o','HostKeyAlias=still-fawn.maas']
    run(ssh+['root@still-fawn.maas','true'])
    import shlex
    for dataset,target in [('local-2TB-zfs/household-video-control',CONTROL),('local-2TB-zfs/household-video-runtime',R)]:
        present=subprocess.run(['zfs','list','-H','-o','mountpoint',dataset],text=True,capture_output=True)
        if present.returncode:
            if target.exists() and any(target.iterdir()):raise ValueError('nonempty_destination:'+str(target))
            run(['zfs','create','-o','mountpoint='+str(target),'-o','compression=lz4',dataset])
        elif present.stdout.strip()!=str(target):raise ValueError('dataset_mountpoint_changed')
    paths=[str(CONTROL),str(R),'/var/tmp/photo-geometry-20261129-v1/bundle/site','/var/tmp/household-video-decoder-1baa4ab43583a6c9']
    for path in paths:
        status('copying',path=path)
        target=Path(path);target.mkdir(parents=True,exist_ok=True)
        argv=['rsync','-aH','--numeric-ids','--protect-args','--stats','--exclude=__pycache__','--exclude=*.pyc','--exclude=/queue.sqlite3*','-e',shlex.join(ssh),'root@still-fawn.maas:'+path+'/',path+'/']
        run(argv)
    status('staged_inactive',queue_copied=False,services_started=False)

if __name__=='__main__':main()
