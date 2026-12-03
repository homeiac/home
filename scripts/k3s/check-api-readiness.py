"""Check every inventoried K3s API with existing kubeconfig credentials/trust."""
import concurrent.futures,json,os,re,subprocess,time
from pathlib import Path
inventory=(Path(__file__).resolve().parents[2]/'proxmox/inventory.txt').read_text()
def check(name):
 line=next(l for l in inventory.splitlines() if '# '+name+' ' in l)
 address=line.split()[0];start=time.time()
 r=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--server=https://'+address+':6443','--request-timeout=8s','get','--raw=/readyz'],capture_output=True,text=True,timeout=12)
 return {'node':name,'address':address,'observed':time.time(),'seconds':time.time()-start,'ready':r.returncode==0 and r.stdout.strip()=='ok','error':r.stderr[:1000]}
if __name__=='__main__':
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:v=list(pool.map(check,['k3s-vm-pumped-piglet-gpu','k3s-vm-still-fawn','k3s-vm-pve','k3s-vm-fun-bedbug']))
 p=Path('/private/tmp/k3s-readiness-'+str(time.time_ns())+'.json');p.write_text(json.dumps(v));print(json.dumps(v));raise SystemExit(0 if all(r['ready'] for r in v) else 1)
