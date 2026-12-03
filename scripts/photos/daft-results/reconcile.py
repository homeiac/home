"""Request normal Flux reconciliation of committed Daft configuration."""
import os
from pathlib import Path
import subprocess
import time
from check_api import kubectl_command

env = {**os.environ, 'KUBECONFIG': str(Path.home() / 'kubeconfig')}
for kind, name in (('gitrepository', 'flux-system'), ('kustomization', 'flux-system'),
                   ('kustomization', 'photo-enrichment-preview')):
    subprocess.run(kubectl_command()+['--request-timeout=15s','-n','flux-system','annotate',
        kind,name,'reconcile.fluxcd.io/requestedAt='+str(time.time_ns()),'--overwrite'],
        env=env,check=True,timeout=20)
