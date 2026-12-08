"""Install repeatable Mac/Piglet Daft workers for an existing GPS backfill scope.

Prepare first while the baseline continues. Activate only after the migration's
drain/admission receipt exists. Existing library workers and sign-ins are reused
without changing their services, plans, or budgets.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

from enrichment_client import remote
from enrichment_repository import encoded,digest
from rollout_io import seal

INSTALL=r'''
import hashlib,json,os,pathlib,subprocess,sys
p=json.load(sys.stdin);os.umask(0o077)
root=pathlib.Path('/var/lib/household-video/coordinator-v1/backfill-fleet')/p['revision']
root.mkdir(parents=True,exist_ok=True)
for name,raw in p['files'].items():
 if pathlib.Path(name).name!=name:raise ValueError('file_name')
 path=root/name;data=raw.encode()
 if path.exists() and path.read_bytes()!=data:raise ValueError('immutable_fleet_release')
 if not path.exists():path.write_bytes(data)
results=[]
for slot in p['slots']:
 unit='video-backfill-piglet-'+str(slot)
 text='[Unit]\nDescription=Daft GPS backfill worker '+str(slot)+'\nAfter=network-online.target\nWants=network-online.target\n[Service]\nType=simple\nExecStart=/usr/bin/python3 '+str(root/'supervise_backfill_pod.py')+' '+str(root/(str(slot)+'.json'))+'\nRestart=always\nRestartSec=15\n[Install]\nWantedBy=multi-user.target\n'
 path=pathlib.Path('/etc/systemd/system')/(unit+'.service')
 if path.exists() and path.read_text()!=text:raise ValueError('existing_fleet_service_requires_drain')
 if not path.exists():path.write_text(text)
 subprocess.run(['systemctl','daemon-reload'],check=True)
 subprocess.run(['systemctl','enable','--now',unit],check=True,capture_output=True)
 status=subprocess.check_output(['systemctl','show',unit,'-p','Id,ActiveState,MainPID,NRestarts'],text=True)
 results.append({'unit':unit,'status':status})
print(json.dumps({'root':str(root),'services':results}))
'''


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deployment',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--piglet-workers',type=int,default=4)
    parser.add_argument('--mac-workers',type=int,default=4)
    parser.add_argument('--activate',action='store_true')
    parser.add_argument('--incremental-summaries', action='store_true',
                        help='Stage an incremental-summary server and matching Daft workers')
    args=parser.parse_args()
    if min(args.piglet_workers,args.mac_workers)<1:parser.error('positive worker counts required')
    source=Path(__file__).resolve().parent;root=args.output.resolve()
    previous=json.loads((args.deployment/'worker-plan.json').read_bytes())
    adapter=args.deployment/'adapter-plan.json'
    if not (root/'release/release.json').exists():
        command = [sys.executable, str(source/'install_general_scale.py'), '--plan', str(adapter),
                   '--output', str(root/'release')]
        if args.incremental_summaries:
            command.append('--incremental-summaries')
        subprocess.run(command, check=True)
    release=json.loads((root/'release/release.json').read_bytes())
    if args.incremental_summaries and not release.get('incremental_summaries'):
        parser.error('use a new output directory for a different summary policy')
    workers=[];files={'supervise_backfill_pod.py':(source/'supervise_backfill_pod.py').read_text()}
    for host,count in (('Piglet',args.piglet_workers),('Mac',args.mac_workers)):
        for slot in range(1,count+1):
            owner=previous['profile']+'-'+host.lower()+'-'+str(slot)
            output=(previous['output']+'/fleet/'+owner if host=='Piglet' else
                    str(Path(previous['config']['mps_runtime']).parent/'rough-vision/backfill-fleet'/owner))
            plan={'config':previous['config'],'release':release,'profile':previous['profile'],
                  'owner':owner,'physical_host':host,'kind':'general_chunk','claim_id':'fleet',
                  'output':output,'drain_max_tasks':None,'backfill_fleet':True}
            path=root/'workers'/owner/'plan.json';seal(path,encoded(plan))
            if host=='Piglet':
                staged=path.parent/'stage'
                if not (staged/'deployment.json').exists():
                    subprocess.run([sys.executable,str(source/'run_piglet_worker.py'),'--plan',str(path),
                                    '--output',str(staged),'--stage-only'],check=True)
                files[str(slot)+'.json']=encoded({'command':json.loads((staged/'command.json').read_bytes())}).decode()
            workers.append({'host':host,'slot':slot,'plan':str(path),'owner':owner})
    fleet={'profile':previous['profile'],'workers':workers,'release':release,'legacy_deployment':str(args.deployment.resolve())}
    seal(root/'fleet.json',encoded(fleet))
    if args.activate:
        if not (root/'migration/seed.json').exists():raise ValueError('drained_migration_receipt_required')
        if not (root/'piglet-services.json').exists():
            value=remote('pumped-piglet',INSTALL,{'files':files,'revision':digest(files),'slots':list(range(1,args.piglet_workers+1))})
            seal(root/'piglet-services.json',encoded(value))
        for worker in workers:
            if worker['host']!='Mac':continue
            receipt=root/'workers'/worker['owner']/'service'
            if (receipt/'launch.json').exists():continue
            subprocess.run([sys.executable,str(source/'install_mac_general_worker.py'),'--plan',str(adapter),
                            '--release',str(root/'release/release.json'),'--output',str(receipt),
                            '--slot',str(worker['slot']),'--worker-plan',worker['plan']],check=True)
        if not (root/'activated.json').exists():seal(root/'activated.json',encoded({'observed':time.time(),'profile':previous['profile']}))
    print(json.dumps({'profile':previous['profile'],'backends':['Mac','Piglet'],
                      'workers':len(workers),'activated':args.activate,'root':str(root)}))


if __name__=='__main__':main()
