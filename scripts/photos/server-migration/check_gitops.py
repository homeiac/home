"""Read the exact Flux revision and Piglet installer outcomes."""
import json
import os
from pathlib import Path
import subprocess
import argparse
import time

env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
parser=argparse.ArgumentParser();parser.add_argument('--reconcile',action='store_true');args=parser.parse_args()
if args.reconcile:
    stamp=str(time.time_ns())
    for kind in ('gitrepository','kustomization'):
        subprocess.run(['kubectl','--request-timeout=20s','-n','flux-system','annotate',kind,
                        'photo-enrichment-preview','reconcile.fluxcd.io/requestedAt='+stamp,'--overwrite'],env=env,check=True)
out={}
for resource in ('gitrepository','kustomization'):
    value=json.loads(subprocess.check_output(['kubectl','-n','flux-system','get',resource,'photo-enrichment-preview','-o','json'],env=env,text=True))
    status=value.get('status',{})
    out[resource]={k:status[k] for k in ('artifact','conditions','lastAppliedRevision','lastAttemptedRevision') if k in status}
jobs=json.loads(subprocess.check_output(['kubectl','-n','claudecodeui','get','jobs','-o','json'],env=env,text=True))
out['installers']={j['metadata']['name']:j.get('status',{}) for j in jobs['items'] if j['metadata']['name'] in ('video-index-dc20a15bd610-piglet','video-source-recovery-ea75ce22acc8-piglet')}
Path('/private/tmp/video-piglet-gitops.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
