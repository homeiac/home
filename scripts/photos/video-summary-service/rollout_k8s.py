#!/usr/bin/env python3
"""Request Flux reconciliation of committed resources without applying manifests."""
import datetime,json,os,subprocess,time
from pathlib import Path
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
kub=['kubectl','--request-timeout=20s']
if os.environ.get('K3S_API'):kub+=['--server='+os.environ['K3S_API']]
revision=None
for resource in ('gitrepository.source.toolkit.fluxcd.io','kustomization.kustomize.toolkit.fluxcd.io'):
    stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
    subprocess.run(kub+['annotate',resource,'flux-system','-n','flux-system','reconcile.fluxcd.io/requestedAt='+stamp,'--overwrite'],check=True)
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        state=json.loads(subprocess.check_output(kub+['get',resource,'flux-system','-n','flux-system','-o','json']))['status']
        if state.get('lastHandledReconcileAt')==stamp or (revision and state.get('lastAppliedRevision')==revision):
            ready=next(c for c in state['conditions'] if c['type']=='Ready')
            if ready['status']!='True':
                time.sleep(3)
                continue
            if resource.startswith('gitrepository'): revision=state['artifact']['revision']
            print(resource+': '+ready['message'],flush=True)
            break
        time.sleep(3)
    else:raise TimeoutError(resource)
subprocess.run(kub+['rollout','status','deployment/video-summary','-n','video-summary','--timeout=180s'],check=True)
subprocess.run(kub+['get','deployment,pods,service,vpa','-n','video-summary'],check=True)
