"""Prioritize K3s on a one-core member without quotas, restarts or pod signals.

Apply through the approved Proxmox guest-exec route. systemd persists properties;
keep an original-properties receipt for rollback before the first change.
"""
import argparse,json,os,socket,subprocess,time
from pathlib import Path

def main(apply=False, k3s_only=False):
    if socket.gethostname() not in ('k3s-vm-fun-bedbug','k3s-vm-pumped-piglet-gpu'):raise ValueError('unexpected_control_plane')
    if socket.gethostname()=='k3s-vm-pumped-piglet-gpu' and not k3s_only:raise ValueError('piglet_service_only_required')
    if not Path('/sys/fs/cgroup/cgroup.controllers').exists():raise ValueError('cgroup_v2_required')
    props=['MainPID','NRestarts','ActiveState','CPUWeight']
    def state(unit):
        return dict(l.split('=',1) for l in subprocess.check_output(['systemctl','show',unit,*['-p'+p for p in props]],text=True).splitlines())
    before={u:state(u) for u in (('k3s.service',) if k3s_only else ('system.slice','k3s.service'))}
    if before['k3s.service']['ActiveState'] not in ('active','activating') or int(before['k3s.service']['MainPID'])<=0:raise ValueError('k3s_process_absent')
    folder=Path('/var/lib/k3s-control-plane-repair');folder.mkdir(exist_ok=True,mode=0o700)
    receipt=folder/'original-cpu-weights.json'
    if apply:
        if not receipt.exists():receipt.write_text(json.dumps({'observed':time.time(),'states':before}))
        for unit in before:subprocess.run(['systemctl','set-property',unit,'CPUWeight=1000'],check=True)
    after={u:state(u) for u in before}
    if any(after['k3s.service'][p]!=before['k3s.service'][p] for p in ('MainPID','NRestarts')):raise ValueError('k3s_identity_changed')
    out={'observed':time.time(),'apply':apply,'before':before,'after':after,'restarts':0,'pod_signals':0,'cpu_quota_added':False}
    if apply:(folder/'applied.json').write_text(json.dumps(out))
    print(json.dumps(out))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true');parser.add_argument('--k3s-only',action='store_true');args=parser.parse_args();main(args.apply,args.k3s_only)
