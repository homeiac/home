"""Deploy an authorized manifest as a finite Daft GPS and face backfill."""
import argparse,json,subprocess,sys
from pathlib import Path
from enrichment_repository import encoded,digest
from rollout_io import seal

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True);parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--reconcile-faces',action='store_true',help='Revisit failed face rows and refresh persisted native identities; no description work')
    parser.add_argument('--reconcile-preflight',action='store_true',help='Recheck failed location reads only; never invoke model work')
    args=parser.parse_args()
    if not 1<=args.workers<=8:parser.error('workers must be 1..8')
    if args.reconcile_faces and args.reconcile_preflight:parser.error('choose one reconciliation')
    manifest=json.loads(args.manifest.read_bytes());plan=json.loads(args.plan.read_bytes())
    selected=[r for r in manifest['description_candidates'] if r['whole_video_saved'] and r['scopes_without_gps_adapter']]
    key=digest(manifest)[:20];profile='general-gps-backfill-'+key;root=args.output.resolve()
    config=plan['server_config'];config.update(profile=profile,saved_sources={},
        state_root='/var/lib/household-video/coordinator-v1/general-rough/'+profile,
        refresh_assets=[r['asset'] for r in selected],
        refresh_bindings={r['asset']:[r['source_sha256'],r['binding_digest']] for r in selected})
    seal(root/'adapter-plan.json',encoded(plan));seal(root/'manifest.json',encoded(manifest))
    source=Path(__file__).resolve().parent
    if not (root/'release/release.json').exists():
        subprocess.run([sys.executable,str(source/'install_general_scale.py'),'--plan',str(root/'adapter-plan.json'),'--output',str(root/'release')],check=True)
    worker={'config':plan['transport_config'],'release':json.loads((root/'release/release.json').read_bytes()),
        'profile':profile,'owner':profile,'physical_host':'Piglet','kind':'general_chunk','claim_id':key,
        'output':'/state/rough-general/attempts/backfill-'+key,'drain_max_tasks':1,
        'backfill_manifest':manifest,'backfill_workers':args.workers}
    if args.reconcile_faces:worker['face_only']=True
    if args.reconcile_preflight:worker['preflight_only']=True
    mode='face-reconcile' if args.reconcile_faces else 'preflight-reconcile' if args.reconcile_preflight else 'worker'
    worker_path=root/(mode+'-plan.json')
    seal(worker_path,encoded(worker))
    if args.resume or not (root/'execution/detached.json').exists():
        import time
        execution=root/('resume-'+str(time.time_ns()) if args.resume else 'execution')
        subprocess.run([sys.executable,str(source/'run_piglet_worker.py'),'--plan',str(worker_path),
            '--output',str(execution),'--detach']+(['--resume'] if args.resume else []),check=True)
        (root/(mode+'-launch.json' if mode!='worker' else 'active-launch.json')).write_bytes((execution/'detached.json').read_bytes())
    print(json.dumps({'profile':profile,'description_candidates':len(selected),'face_videos':len(manifest['face_candidates']),
        'engine':'Daft','workers':args.workers,'output':worker['output']}))

if __name__=='__main__':main()
