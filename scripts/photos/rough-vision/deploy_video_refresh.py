"""Deploy the current adapter and run one repeatable, isolated video refresh.

An explicit request ID freezes the source/context and claims. Repeating the same
output resumes receipts, never silently repeats an unknown model request.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from uuid import UUID
from enrichment_repository import digest,encoded
from rollout_io import seal

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--asset',type=lambda v:str(UUID(v)),required=True)
    parser.add_argument('--request-id',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--resume',action='store_true',help='Run the same claims in foreground; completed receipts replay without inference')
    args=parser.parse_args();root=args.output.resolve();source=Path(__file__).resolve().parent
    plan=json.loads(args.plan.read_bytes());key=digest([args.asset,args.request_id])[:20]
    config=plan['server_config'];config['profile']='general-refresh-'+key
    config['state_root']='/var/lib/household-video/coordinator-v1/general-rough/'+config['profile']
    config['saved_sources']={};config['refresh_assets']=[args.asset]
    seal(root/'adapter-plan.json',encoded(plan))
    if not (root/'release/release.json').exists():
        subprocess.run([sys.executable,str(source/'install_general_scale.py'),'--plan',str(root/'adapter-plan.json'),'--output',str(root/'release')],check=True)
    release=json.loads((root/'release/release.json').read_bytes())
    worker={'config':plan['transport_config'],'release':release,'profile':config['profile'],
        'owner':'video-refresh-'+key,'physical_host':'Piglet','kind':'general_chunk',
        'refresh_asset':args.asset,'refresh_id':args.request_id,'claim_id':key,
        'output':'/state/rough-general/attempts/refresh-'+key,'drain_max_tasks':1}
    seal(root/'worker-plan.json',encoded(worker))
    if args.resume:
        import time
        subprocess.run([sys.executable,str(source/'run_piglet_worker.py'),'--plan',str(root/'worker-plan.json'),
            '--output',str(root/('resume-'+str(time.time_ns())))],check=True)
    elif not (root/'execution/detached.json').exists():
        subprocess.run([sys.executable,str(source/'run_piglet_worker.py'),'--plan',str(root/'worker-plan.json'),
            '--output',str(root/'execution'),'--detach'],check=True)
    print(json.dumps({'profile':config['profile'],'release':release['digest'],'output':worker['output']}))

if __name__=='__main__':main()
