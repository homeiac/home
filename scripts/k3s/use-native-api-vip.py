"""Move native metadata to the existing TLS-verified HA API; preserve credentials."""
import json,os,subprocess,time
from pathlib import Path
if os.uname().nodename!='pumped-piglet':raise ValueError('host_scope')
config=Path('/var/lib/household-video/kubeconfig');kubectl='/var/lib/household-video/kubectl';vip=os.environ.get('K3S_RECOVERY_API','https://192.168.4.79:6443')
if vip not in ('https://192.168.4.79:6443','https://192.168.4.212:6443'):raise ValueError('approved_api_required')
base=[kubectl,'--kubeconfig',str(config),'--request-timeout=8s']
def run(args):return subprocess.check_output(base+args,text=True,timeout=12)
view=json.loads(run(['config','view','--minify','-o','json']));cluster=view['clusters'][0]
if cluster['cluster']['server'] not in ('https://192.168.4.210:6443','https://192.168.4.79:6443','https://192.168.4.212:6443'):raise ValueError('unexpected_api_endpoint')
if run(['--server='+vip,'get','--raw=/readyz']).strip()!='ok':raise ValueError('vip_not_ready')
uids=[run(['--server='+server,'get','namespace','kube-system','-o','jsonpath={.metadata.uid}']) for server in ('https://192.168.4.193:6443',vip)]
if not uids[0] or uids[0]!=uids[1]:raise ValueError('vip_cluster_mismatch')
folder=Path('/var/lib/k3s-control-plane-repair');folder.mkdir(exist_ok=True,mode=0o700)
backup=folder/'native-kubeconfig-before-api-failover'
if not backup.exists():backup.write_bytes(config.read_bytes());backup.chmod(0o600)
run(['config','set-cluster',cluster['name'],'--server='+vip]);config.chmod(0o600)
if run(['get','--raw=/readyz']).strip()!='ok':raise ValueError('selected_vip_not_ready')
print(json.dumps({'observed':time.time(),'old_server':cluster['cluster']['server'],'server':vip,'same_cluster_uid':uids[0],'credentials_changed':False,'services_restarted':0}))
