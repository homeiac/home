"""Probe inventoried, observed K3s control-plane endpoints with existing TLS auth."""
import json
import os
from pathlib import Path
import re
import subprocess

def kubectl_command() -> list[str]:
    """Use an optional inventoried endpoint without editing global kubeconfig."""
    server=os.environ.get('DAFT_KUBE_SERVER')
    if not server:return ['kubectl']
    inventory=(Path(__file__).resolve().parents[3]/'proxmox/inventory.txt').read_text()
    addresses=re.findall(r'^(\d+\.\d+\.\d+\.\d+)\s+# k3s-vm-',inventory,re.M)
    if server not in ['https://'+ip+':6443' for ip in addresses]:raise ValueError('uninventoried_endpoint')
    return ['kubectl','--server',server]

def main() -> None:
    """Read readiness without changing kubeconfig or disabling verification."""
    root=Path(__file__).resolve().parents[3]
    inventory=(root/'proxmox/inventory.txt').read_text()
    names=['k3s-vm-pve','k3s-vm-fun-bedbug','k3s-vm-still-fawn','k3s-vm-pumped-piglet-gpu']
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    results=[]
    for name in names:
        match=re.search(r'^(\d+\.\d+\.\d+\.\d+)\s+# '+re.escape(name)+r'\s',inventory,re.M)
        if not match:raise ValueError('inventory_missing:'+name)
        server='https://'+match[1]+':6443'
        p=subprocess.run(['kubectl','--request-timeout=5s','--server',server,'get','--raw=/readyz'],env=env,capture_output=True,text=True,timeout=8)
        results.append({'node':name,'server':server,'exit':p.returncode,'response':p.stdout,'error':p.stderr})
    (Path(__file__).parent/'private/api-health.json').write_text(json.dumps(results,indent=2))
    print(json.dumps(results))

if __name__=='__main__':main()
