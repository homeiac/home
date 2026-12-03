"""Drain only Daft's obsolete, unready Helm deployments after a reviewed move.

The selected HelmRelease must already request the Piglet head while the actual
head still targets pressured PVE. Zero supplemental frames and no started GPU
worker containers are required. No native video service, queue or claim changes.
The server-side Helm reconciler restores the reviewed desired replica counts.
"""
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import INSTALL, remote

CODE=r'''import json,pathlib,subprocess,time
kub=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=15s']
def get(kind,name):return json.loads(subprocess.check_output(kub+['-n','claudecodeui','get',kind,name,'-o','json'],timeout=20))
release=get('helmrelease','household-video-daft')
head=get('deployment','household-video-daft-head');worker=get('deployment','household-video-daft-worker')
desired=release['spec']['values']['head']['nodeSelector']['kubernetes.io/hostname']
actual=head['spec']['template']['spec']['nodeSelector']['kubernetes.io/hostname']
if desired!='k3s-vm-pumped-piglet-gpu' or actual!='k3s-vm-pve':raise ValueError('reviewed_head_move_not_pending')
if not any(c['type']=='Reconciling' and c['status']=='True' for c in release['status']['conditions']):raise ValueError('no_obsolete_helm_wait')
pods=json.loads(subprocess.check_output(kub+['-n','claudecodeui','get','pods','-l','app.kubernetes.io/instance=household-video-daft,app.kubernetes.io/component=gpu-worker','-o','json'],timeout=20))['items']
started=[p['metadata']['name'] for p in pods if p['status']['phase'] in ('Pending','Running') and any(c.get('state',{}).get('running') for c in p['status'].get('containerStatuses',[]))]
if started:raise ValueError('gpu_work_may_be_active')
p=subprocess.run(kub+['-n','database','exec','-i','postgres-postgresql-0','--','psql','-XqAt','-U','postgres','-d','photo_enrichment','-v','ON_ERROR_STOP=1'],input='SELECT count(*) FROM household_video_daft.frames;',text=True,capture_output=True,timeout=25)
if p.returncode or p.stdout.strip()!='0':raise ValueError('nonempty_or_unverified_daft_output')
root=pathlib.Path('/var/lib/household-video-daft/rollout-recovery');root.mkdir(parents=True,exist_ok=True)
receipt={'observed':time.time(),'desired_head':desired,'obsolete_head':actual,'release_generation':release['metadata']['generation'],
 'native_service_mutations':0,'started_gpu_workers':started,'old_head_ready':head.get('status',{}).get('readyReplicas',0),'deployments':[]}
path=root/(str(time.time_ns())+'.json')
path.write_text(json.dumps(receipt,sort_keys=True))
for item in (worker,head):
 name=item['metadata']['name']
 if item['spec'].get('replicas')!=1:raise ValueError('unexpected_replica_count')
 p=subprocess.run(kub+['-n','claudecodeui','scale','deployment',name,'--current-replicas=1','--replicas=0'],capture_output=True,text=True,timeout=20)
 receipt['deployments'].append({'name':name,'exit':p.returncode});path.write_text(json.dumps(receipt,sort_keys=True))
 if p.returncode:raise RuntimeError('daft_drain_failed')
receipt['receipt']=str(path);print(json.dumps(receipt))'''

if __name__=='__main__':
    pin=hashlib.sha256(CODE.encode()).hexdigest()
    installed=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':{'unblock_rollout.py':CODE}})
    LAUNCH="import json,subprocess,sys;p=json.load(sys.stdin);unit='household-video-daft-unblock-'+p['pin'][:12];subprocess.run(['systemd-run','--unit='+unit,'--collect','/usr/bin/python3',p['path']],check=True);print(json.dumps({'unit':unit}))"
    print(json.dumps(remote('pumped-piglet',LAUNCH,{'pin':pin,'path':installed['unblock_rollout.py']})))
