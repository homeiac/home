"""Recover only the already-faulted VM108 after QEMU explicitly requires reset.

Requires a fresh authenticated surviving quorum and logical etcd backup, exact
QEMU identity, unchanged config, positive failed resume and zero disk failures.
One durable action intent prevents automatic reset loops after lost responses.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from resume_vm108 import commit_intent, status, validate


def validate_quorum(proof, now):
    """Only fresh evidence for the two surviving voters permits VM recovery."""
    expected={'https://192.168.4.193:2379','https://192.168.4.192:2379'}
    if (not 0<=now-proof['observed']<=120 or proof.get('snapshot_bytes',0)<=0
            or not re.fullmatch('[0-9a-f]{64}',proof.get('snapshot_sha256',''))
            or proof.get('alarms',{}).get('alarms')
            or len(proof.get('health',[]))!=2
            or {row.get('endpoint') for row in proof['health']}!=expected
            or not all(row.get('health') is True for row in proof['health'])):
        raise ValueError('fresh_backed_up_surviving_quorum_required')
    members=proof['members'];peers={url for member in members for url in member['peerURLs']}
    if (len(members)!=3 or any(m.get('isLearner') for m in members)
            or peers!={'https://'+ip+':2380' for ip in ('192.168.4.212','192.168.4.193','192.168.4.192')}):
        raise ValueError('three_expected_voters_required')
    rows=proof['status'];leaders={r['Status']['leader'] for r in rows}
    if ({r['Endpoint'] for r in rows}!=expected or len(rows)!=2
            or len(leaders)!=1 or not leaders<={r['Status']['header']['member_id'] for r in rows}
            or len({r['Status']['raftTerm'] for r in rows})!=1
            or {r['Status']['header']['cluster_id'] for r in rows}!={proof['cluster_id']}):
        raise ValueError('surviving_voters_must_agree')


def execute(expected_pid, packet):
    """Run under Still host systemd; no host reboot, devices, membership or claims."""
    if os.uname().nodename!='still-fawn':raise ValueError('still_host_required')
    proof=json.loads(packet.read_bytes());validate_quorum(proof,time.time())
    before=status();config=subprocess.check_output(['qm','config','108'],text=True,timeout=10)
    validate(before,expected_pid,config)
    base=Path('/var/lib/still-fawn-video-recovery')
    failures=[json.loads(path.read_bytes()) for path in base.glob('resume-*/result.json')]
    if not any(r.get('expected_pid')==expected_pid and r.get('same_qemu_process') is True
               and r.get('resume_exit')==255 and r.get('qmp_after')=='internal-error'
               and 'Resetting the Virtual Machine is required' in r.get('stderr','') for r in failures):
        raise ValueError('positive_qemu_reset_requirement_missing')
    root=base/('reset-'+str(time.time_ns()));root.mkdir(mode=0o700)
    (root/'before-config.txt').write_text(config);(root/'before.json').write_text(json.dumps(before,sort_keys=True))
    (root/'quorum-backup.json').write_bytes(packet.read_bytes())
    log=subprocess.check_output(['journalctl','--no-pager','-n','60','_PID='+str(expected_pid)],text=True,timeout=5)
    (root/'before-qemu.log').write_text(log)
    if 'kvm run failed Bad address' not in log:raise ValueError('expected_kvm_fault_missing')
    validate(status(),expected_pid,config);validate_quorum(proof,time.time())
    if subprocess.check_output(['qm','config','108'],text=True,timeout=10)!=config:raise ValueError('vm108_config_changed')
    boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();intents=base/'reset-intents';intents.mkdir(mode=0o700,exist_ok=True)
    intent=commit_intent(intents,boot,expected_pid,{'observed':time.time(),'action':'qm_reset_108','pid':expected_pid,
        'receipt_directory':str(root),'quorum_sha256':hashlib.sha256(packet.read_bytes()).hexdigest()})
    command=subprocess.run(['qm','reset','108'],text=True,capture_output=True,timeout=30)
    result={'observed':time.time(),'action':'qm_reset_108','expected_qemu_pid':expected_pid,'exit':command.returncode,
        'stdout':command.stdout,'stderr':command.stderr,'host_reboot':False,'claim_changes':0,'membership_changes':0,
        'intent':str(intent),'receipt_directory':str(root),'after':status()}
    (root/'result.json').write_text(json.dumps(result,sort_keys=True));print(json.dumps(result),flush=True)
    if command.returncode:raise SystemExit(1)
    # Server-owned observation survives the Mac disconnecting. Never retry reset.
    while True:
        after=status();observation={'observed':time.time(),'qmpstatus':after.get('qmpstatus')}
        guest=subprocess.run(['qm','guest','exec','108','--timeout','5','--','/usr/bin/python3','-c',
            'import json,pathlib,time;print(json.dumps({"boot_id":pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip(),"uptime":pathlib.Path("/proc/uptime").read_text().split()[0]}))'],text=True,capture_output=True,timeout=10)
        if guest.returncode==0:
            response=json.loads(guest.stdout)
            if response.get('exited') and response.get('exitcode')==0:
                observation['guest']=json.loads(response['out-data'])
        (root/'boot-progress.json').write_text(json.dumps(observation,sort_keys=True))
        if observation.get('guest') and after.get('qmpstatus')=='running':break
        if after.get('qmpstatus')=='internal-error':raise RuntimeError('vm108_reset_did_not_clear_kvm_fault')
        time.sleep(5)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--on-host',action='store_true');parser.add_argument('--expected-pid',type=int,required=True);parser.add_argument('--quorum-receipt',type=Path,required=True);args=parser.parse_args()
    if args.on_host:execute(args.expected_pid,args.quorum_receipt)
    else:
        from start_handoff import INSTALL,remote
        ref=json.loads(args.quorum_receipt.read_bytes())
        read="import json,pathlib,sys;p=json.load(sys.stdin);print(pathlib.Path(p['path']).read_text())"
        proof=remote('fun-bedbug',read,{'path':ref['receipt']});validate_quorum(proof,time.time())
        here=Path(__file__).parent;files={name:(here/name).read_text() for name in ('reset_vm108.py','resume_vm108.py')};pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
        installed=remote('still-fawn',INSTALL,{'bundle':pin,'files':files})
        launch=r'''import json,pathlib,subprocess,sys
p=json.load(sys.stdin);root=pathlib.Path(p['script']).parent;packet=root/('quorum-'+str(p['proof']['observed'])+'.json');packet.write_text(json.dumps(p['proof'],sort_keys=True));u='household-video-vm108-reset-'+p['pin'][:12]
subprocess.run(['systemd-run','--unit='+u,'--collect','--property=TimeoutStopSec=infinity','/usr/bin/python3',p['script'],'--on-host','--expected-pid',str(p['pid']),'--quorum-receipt',str(packet)],check=True);print(json.dumps({'unit':u,'expected_pid':p['pid'],'host_reboot':False}))'''
        print(json.dumps(remote('still-fawn',launch,{'pin':pin,'script':installed['reset_vm108.py'],'pid':args.expected_pid,'proof':proof})))
