"""Protect the single control-plane VM from host batch CPU contention, live.

No quotas or signals. Indexer state is checked before/after; original property is
saved for rollback. Only the inventoried sole VM105 scope is allowed.
"""
import json,os,subprocess,time
from pathlib import Path

def main():
    if os.uname().nodename!='pumped-piglet':raise ValueError('host_scope')
    group=Path('/sys/fs/cgroup/qemu.slice')
    if {p.name for p in group.glob('*.scope')}!={'105.scope'}:raise ValueError('unexpected_vm_scope')
    def index():return subprocess.check_output(['systemctl','show','household-video-index','-p','MainPID','-p','ActiveState'],text=True)
    before=index()
    if 'ActiveState=active' not in before:raise ValueError('index_not_running')
    folder=Path('/var/lib/k3s-control-plane-repair');folder.mkdir(exist_ok=True,mode=0o700)
    original=folder/'qemu-original-cpu-weight.json'
    if not original.exists():original.write_text(json.dumps({'observed':time.time(),'weight':(group/'cpu.weight').read_text(),'index':before}))
    subprocess.run(['systemctl','set-property','qemu.slice','CPUWeight=1000'],check=True)
    after=index()
    if after!=before:raise ValueError('index_identity_changed')
    out={'observed':time.time(),'qemu_cpu_weight':(group/'cpu.weight').read_text().strip(),'index':after,'vm_restarts':0,'service_restarts':0,'signals':0,'cpu_quota_added':False}
    (folder/'qemu-priority-applied.json').write_text(json.dumps(out));print(json.dumps(out))
if __name__=='__main__':main()
