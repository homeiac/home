"""Request normal Flux reconciliation of committed household-video IaC."""
import json
from pathlib import Path
import re
import subprocess

CODE=r'''import json,subprocess,time
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','-n','flux-system']
stamp=str(time.time_ns())
for name in ('flux-system','photo-enrichment-preview'):
 for kind in ('gitrepository','kustomization'):
  current=json.loads(subprocess.check_output(k+['get',kind,name,'-o','json'],text=True));status=current.get('status',{})
  print(json.dumps({'kind':kind,'name':name,'revision':status.get('lastAppliedRevision',status.get('artifact',{}).get('revision')),'conditions':status.get('conditions')}),flush=True)
  subprocess.run(k+['annotate',kind,name,'reconcile.fluxcd.io/requestedAt='+stamp,'--overwrite'],check=True)
'''
repo=Path(__file__).resolve().parents[3]
address=re.search(r'^([0-9.]+)\s+# still-fawn\s*$',(repo/'proxmox/inventory.txt').read_text(),re.M).group(1)
r=subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias=still-fawn.maas','root@still-fawn.maas','python3 -'],input=CODE,text=True,capture_output=True)
print(r.stdout);print(r.stderr);raise SystemExit(r.returncode)
