"""Back up healthy etcd quorum before recovery of the already-paused VM108.

Uses the inventoried Fun Proxmox host and qm guest exec114, never guest SSH.
This saves logical etcd state, not a passthrough-VM snapshot. No VM action here.
"""
import hashlib
import json
from pathlib import Path
from start_handoff import INSTALL,remote

GUEST=r'''import hashlib,json,pathlib,subprocess,time
root=pathlib.Path('/var/lib/k3s-control-plane-repair')/('before-vm108-reset-'+str(time.time_ns()));root.mkdir(mode=0o700,parents=True)
binary=pathlib.Path('/var/tmp/k3s-diagnostics/v3.6.6/etcdctl')
if not binary.is_file():raise ValueError('verified_etcdctl_missing')
tls=pathlib.Path('/var/lib/rancher/k3s/server/tls/etcd')
base=[str(binary),'--cacert='+str(tls/'server-ca.crt'),'--cert='+str(tls/'server-client.crt'),'--key='+str(tls/'server-client.key'),'--endpoints=https://192.168.4.193:2379,https://192.168.4.192:2379','--command-timeout=5s','--dial-timeout=3s','-w','json']
def query(args):return json.loads(subprocess.check_output(base+args,timeout=15))
members=query(['member','list'])['members'];status=query(['endpoint','status']);health=query(['endpoint','health']);alarms=query(['alarm','list'])
if len(members)!=3 or any(m.get('isLearner') for m in members):raise ValueError('three_voters_required')
peers={url for m in members for url in m['peerURLs']}
if peers!={'https://'+ip+':2380' for ip in ('192.168.4.212','192.168.4.193','192.168.4.192')}:raise ValueError('unexpected_voter_topology')
if len(health)!=2 or not all(r.get('health') is True for r in health):raise ValueError('surviving_quorum_unhealthy')
leaders={r['Status']['leader'] for r in status};terms={r['Status']['raftTerm'] for r in status};clusters={r['Status']['header']['cluster_id'] for r in status}
if len(status)!=2 or len(leaders)!=1 or len(terms)!=1 or len(clusters)!=1 or not leaders<={r['Status']['header']['member_id'] for r in status}:raise ValueError('surviving_quorum_not_agreed')
if alarms.get('alarms'):raise ValueError('etcd_alarm')
# Snapshot the authenticated healthy member, preserving credentials in the guest.
snapshot=root/'snapshot.db'
subprocess.run([str(binary),'--cacert='+str(tls/'server-ca.crt'),'--cert='+str(tls/'server-client.crt'),'--key='+str(tls/'server-client.key'),'--endpoints=https://127.0.0.1:2379','--command-timeout=30s','snapshot','save',str(snapshot)],check=True,capture_output=True,timeout=40)
with snapshot.open('rb') as stream:pin=hashlib.file_digest(stream,'sha256').hexdigest()
if snapshot.stat().st_size<=0:raise ValueError('empty_snapshot')
# Repeat after the backup; a transient healthy observation cannot authorize action.
health=query(['endpoint','health'])
if len(health)!=2 or not all(r.get('health') is True for r in health):raise ValueError('quorum_changed_after_snapshot')
out={'observed':time.time(),'members':members,'status':status,'health':health,'alarms':alarms,'snapshot':str(snapshot),'snapshot_bytes':snapshot.stat().st_size,'snapshot_sha256':pin,'etcdctl_sha256':hashlib.file_digest(binary.open('rb'),'sha256').hexdigest(),'cluster_id':next(iter(clusters))}
(root/'receipt.json').write_text(json.dumps(out,sort_keys=True));print(json.dumps(out))'''

HOST=r'''import json,pathlib,subprocess,sys
p=json.load(sys.stdin);result=subprocess.run(['qm','guest','exec','114','--timeout','60','--','/usr/bin/python3','-c',p['guest']],capture_output=True,text=True,timeout=70)
if result.returncode:raise RuntimeError(result.stderr[-2000:])
value=json.loads(result.stdout)
if value.get('exitcode')!=0 or not value.get('exited'):raise RuntimeError(value.get('err-data','guest_not_exited')[-2000:])
out=json.loads(value['out-data']);target=pathlib.Path(p['receipt']);target.write_text(json.dumps(out,sort_keys=True));print(json.dumps(out))'''

if __name__=='__main__':
    files={'snapshot-guest.py':GUEST,'snapshot-host.py':HOST};pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    installed=remote('fun-bedbug',INSTALL,{'bundle':pin,'files':files})
    launch=r'''import json,pathlib,subprocess,sys,shlex
p=json.load(sys.stdin);root=pathlib.Path(p['script']).parent;packet=root/'snapshot-packet.json';packet.write_text(json.dumps({'guest':p['guest'],'receipt':str(root/'snapshot-receipt.json')}));unit='household-video-vm108-quorum-'+p['pin'][:12]
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=TimeoutStopSec=infinity','/bin/sh','-c',shlex.join(['/usr/bin/python3',p['script']])+' < '+shlex.quote(str(packet))],check=True)
print(json.dumps({'unit':unit,'host':'fun-bedbug','receipt':str(root/'snapshot-receipt.json'),'vm_action':False}))'''
    out=remote('fun-bedbug',launch,{'pin':pin,'script':installed['snapshot-host.py'],'guest':GUEST})
    Path('/private/tmp/video-vm108-quorum-selected.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
