"""Finish old coordinator operations and create a consistent migration checkpoint.

Runs on the SOURCE host. Only controller MainPIDs receive their normal SIGTERM.
Remote models are never signalled. A missing exit receipt blocks the checkpoint.
"""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time

S = Path('/var/lib/household-video/coordinator-v1')
UNITS = ['household-video-'+name+'.service' for name in
         ('chunks', 'mac-dispatch', 'adopter', 'source', 'index', 'source-recovery')]
TIMER = 'household-video-source-recovery.timer'

def digest(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream, 'sha256').hexdigest()

def save(path, value):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,sort_keys=True));temp.replace(path)

def props(unit):
    raw=subprocess.check_output(['systemctl','show',unit,'-p','ActiveState','-p','MainPID',
                                 '-p','KillMode','-p','TimeoutStopUSec'],text=True)
    return dict(line.split('=',1) for line in raw.splitlines())

def closure(operations, groups):
    """Validate latest invocation receipts and positive source-host group absence."""
    receipts={};pending=[]
    for path in operations.glob('*/operation.json'):
        operation=json.loads(path.read_bytes())
        for invocation in operation.get('invocations',[]):
            exit_path=path.parent/'fleet-control/children'/invocation['id']/'exit.json'
            if not exit_path.exists():
                pending.append(str(exit_path));continue
            record=json.loads(exit_path.read_bytes());pid=record['process']['pid']
            if record.get('invocation')!=invocation['id'] or type(pid) is not int or pid<=0:
                raise ValueError('invocation_exit_binding')
            if pid in groups:pending.append(str(exit_path)+':group_present');continue
            receipts[str(exit_path)]=digest(exit_path)
    return receipts,pending

def main():
    state=S/'relocation';state.mkdir(mode=0o700,exist_ok=True)
    if (state/'source-closed.json').exists():
        if any(int(props(u)['MainPID']) for u in UNITS):raise RuntimeError('source_restarted_after_fence')
        return
    cfg=json.loads((S/'provider-config.json').read_bytes())
    owner=json.loads(Path(cfg['owner']['path']).read_bytes())
    context=json.loads(Path(owner['config']).read_bytes());runtime=Path(context['runtime'])
    selected={u:props(u) for u in UNITS}
    for unit,v in selected.items():
        if int(v['MainPID']) and (v['KillMode']!='process' or v['TimeoutStopUSec']!='infinity'):
            raise ValueError('unsupported_controller_stop:'+unit)
    save(state/'prior-units.json',selected)
    units=state/'units';units.mkdir(exist_ok=True)
    for unit in UNITS+[TIMER]:
        p=Path('/etc/systemd/system')/unit
        if p.exists():(units/unit).write_bytes(p.read_bytes())
    marker=Path('/etc/household-video/coordinator-relocated')
    marker.parent.mkdir(exist_ok=True);marker.write_text('Destination: pumped-piglet.maas\n')
    for unit in UNITS+[TIMER]:
        d=Path('/etc/systemd/system')/(unit+'.d');d.mkdir(exist_ok=True)
        (d/'99-relocated.conf').write_text('[Unit]\nConditionPathExists=!'+str(marker)+'\n')
    subprocess.run(['systemctl','daemon-reload'],check=True)
    subprocess.run(['systemctl','stop','--no-block',TIMER,*UNITS],check=True)
    while True:
        current={u:props(u) for u in UNITS}
        if any(int(v['MainPID']) for v in current.values()):
            save(state/'freeze-status.json',{'phase':'finishing_controllers','observed':time.time(),'units':current})
            time.sleep(5);continue
        groups={int(x) for x in subprocess.check_output(['ps','-axo','pgid='],text=True).split()}
        receipts,pending=closure(Path(cfg['root'])/'operations',groups)
        # A live metadata helper or an optional Mac poll can also write the queue.
        writers=[]
        for p in Path('/proc').iterdir():
            if not p.name.isdigit() or int(p.name)==os.getpid():continue
            try:
                argv=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
                if str(S) in argv or str(runtime) in argv:writers.append(int(p.name))
            except (FileNotFoundError,PermissionError):pass
        if pending or writers:
            save(state/'freeze-status.json',{'phase':'finishing_owned_children','observed':time.time(),
                 'pending':pending[:20],'pending_count':len(pending),'writers':writers})
            time.sleep(5);continue
        break
    database=runtime/'queue.sqlite3';target=state/'queue.sqlite3'
    # No process can admit new work after the source service and executor fences.
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as source:
        with sqlite3.connect(target) as destination:source.backup(destination)
    with sqlite3.connect(target) as db:
        if db.execute('PRAGMA quick_check').fetchone()!=('ok',):raise ValueError('queue_snapshot_integrity')
        counts=dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
    proof={'schema':'video-coordinator-host-handoff-v1','observed':time.time(),
           'source_host':os.uname().nodename,'source_boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
           'destination':'pumped-piglet.maas','old_writers_reaped':True,'remote_model_signals':0,
           'runtime':str(runtime),'queue_sha256':digest(target),'jobs':counts,'exit_receipts':receipts,
           'config_sha256':digest(S/'provider-config.json')}
    save(state/'source-closed.json',proof)
    save(state/'freeze-status.json',{'phase':'closed','observed':time.time(),'jobs':counts,'exits':len(receipts)})

if __name__=='__main__':main()
