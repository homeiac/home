"""Request GitOps reconciliation through the existing local Kubernetes route."""
from pathlib import Path
import json
import subprocess
import time

if __name__=='__main__':
    base=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s','-n','flux-system']
    stamp=str(time.time_ns())
    for resource in ('gitrepository/flux-system','kustomization/flux-system','kustomization/photo-enrichment-preview'):
        subprocess.run([*base,'annotate','--overwrite',resource,'reconcile.fluxcd.io/requestedAt='+stamp],check=True)
    value=json.loads(subprocess.check_output([*base,'get','gitrepository/flux-system','kustomization/flux-system','kustomization/photo-enrichment-preview','-o','json'],text=True))
    print(json.dumps([{'name':x['metadata']['name'],'kind':x['kind'],
        'revision':x['status'].get('lastAppliedRevision',x['status'].get('artifact',{}).get('revision')),
        'conditions':x['status'].get('conditions',[])} for x in value['items']]))
