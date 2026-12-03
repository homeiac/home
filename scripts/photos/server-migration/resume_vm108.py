"""Attempt one guarded VM108 resume, preserving its memory, processes and claims."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import os


def commit_intent(base,boot,pid,packet):
    """Commit before action; a lost acknowledgment cannot repeat this instance."""
    target=base/('resume-'+boot+'-'+str(pid)+'.intent.json')
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as stream:
        stream.write(json.dumps(packet,sort_keys=True).encode());stream.flush();os.fsync(stream.fileno())
    directory=os.open(base,os.O_RDONLY)
    try:os.fsync(directory)
    finally:os.close(directory)
    return target


def validate(before,expected_pid,config):
    """Never resume a replacement, running, HA-managed, locked or I/O-failed VM."""
    if (before.get('vmid')!=108 or before.get('pid')!=expected_pid
            or before.get('qmpstatus')!='internal-error' or before.get('status')!='running'
            or before.get('ha',{}).get('managed')!=0):raise ValueError('vm108_resume_identity_or_state')
    if any(line.startswith('lock:') for line in config.splitlines()):raise ValueError('vm108_locked')
    if not before.get('blockstat'):raise ValueError('vm108_disk_observation_missing')
    if any(value for disk in before['blockstat'].values() for key,value in disk.items()
           if key.startswith('failed_')):raise ValueError('vm108_disk_error')


def status():
    return json.loads(subprocess.check_output(['pvesh','get','/nodes/still-fawn/qemu/108/status/current','--output-format','json'],text=True,timeout=10))


def execute(expected_pid):
    """No reboot, reset, signals, device changes or claim edits; retain both states."""
    if subprocess.check_output(['hostname','-s'],text=True).strip()!='still-fawn':raise ValueError('still_host_required')
    before=status();config=subprocess.check_output(['qm','config','108'],text=True,timeout=10)
    validate(before,expected_pid,config)
    root=Path('/var/lib/still-fawn-video-recovery')/('resume-'+str(time.time_ns()))
    root.mkdir(parents=True,mode=0o700)
    (root/'before.json').write_text(json.dumps(before,sort_keys=True));(root/'before-config.txt').write_text(config)
    journal=subprocess.check_output(['journalctl','--no-pager','-n','60','_PID='+str(expected_pid)],text=True,timeout=5)
    (root/'before-qemu.log').write_text(journal)
    if 'kvm run failed Bad address' not in journal:raise ValueError('expected_kvm_failure_not_observed')
    validate(status(),expected_pid,config)
    if subprocess.check_output(['qm','config','108'],text=True,timeout=10)!=config:
        raise ValueError('vm108_resume_raced')
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    intent=commit_intent(root.parent,boot,expected_pid,{'observed':time.time(),'pid':expected_pid,
        'receipt_directory':str(root),'config_sha256':hashlib.sha256(config.encode()).hexdigest()})
    command=subprocess.run(['qm','resume','108'],text=True,capture_output=True,timeout=20)
    time.sleep(2);after=status()
    result={'observed':time.time(),'expected_pid':expected_pid,'resume_exit':command.returncode,
        'stdout':command.stdout,'stderr':command.stderr,'qmp_before':before['qmpstatus'],'qmp_after':after.get('qmpstatus'),
        'same_qemu_process':after.get('pid')==expected_pid,'reboot_requested':False,'model_signals':0,'claim_changes':0,
        'config_sha256':hashlib.sha256(config.encode()).hexdigest(),'receipt_directory':str(root),'intent':str(intent)}
    (root/'after.json').write_text(json.dumps(after,sort_keys=True));(root/'result.json').write_text(json.dumps(result,sort_keys=True))
    print(json.dumps(result),flush=True)
    if command.returncode or after.get('qmpstatus')!='running' or after.get('pid')!=expected_pid:raise SystemExit(1)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--on-host',action='store_true');parser.add_argument('--expected-pid',type=int,required=True);args=parser.parse_args()
    if args.on_host:execute(args.expected_pid)
    else:
        from start_handoff import INSTALL,remote
        raw=Path(__file__).read_text();pin=hashlib.sha256(raw.encode()).hexdigest()
        installed=remote('still-fawn',INSTALL,{'bundle':pin,'files':{'resume_vm108.py':raw}})
        launch="import json,subprocess,sys;p=json.load(sys.stdin);u='household-video-vm108-resume-'+p['pin'][:12];subprocess.run(['systemd-run','--unit='+u,'--collect','--property=TimeoutStopSec=infinity','/usr/bin/python3',p['script'],'--on-host','--expected-pid',str(p['pid'])],check=True);print(json.dumps({'unit':u,'expected_pid':p['pid'],'reboot_requested':False}))"
        result=remote('still-fawn',launch,{'pin':pin,'script':installed['resume_vm108.py'],'pid':args.expected_pid})
        Path('/private/tmp/video-vm108-resume-selected.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
