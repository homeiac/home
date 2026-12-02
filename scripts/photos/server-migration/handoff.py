"""Piglet-owned handoff: stage, finish old operations, verify copy, activate.

This process survives disconnection of the optional Mac operator.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import time

STATE=Path('/root/household-video-relocation')
S=Path('/var/lib/household-video/coordinator-v1')

def main():
    p=argparse.ArgumentParser();p.add_argument('--packet',type=Path,required=True);args=p.parse_args()
    cfg=json.loads(args.packet.read_bytes())
    ssh=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','StrictHostKeyChecking=yes',
         '-o','UserKnownHostsFile='+str(STATE/'known_hosts'),'-o','HostName='+cfg['source_address'],
         '-o','HostKeyAlias=still-fawn.maas','root@still-fawn.maas']
    def status(phase,**values):
        path=STATE/'handoff-status.json';temp=path.with_suffix('.tmp')
        temp.write_text(json.dumps({'phase':phase,'observed':time.time(),**values}));temp.replace(path)
    def remote(code):
        result=subprocess.run(ssh+['python3 -'],input=code,text=True,capture_output=True,check=True)
        return json.loads(result.stdout)
    while True:
        stage=json.loads((STATE/'stage-status.json').read_bytes())
        if stage['phase']=='staged_inactive':break
        if subprocess.run(['systemctl','is-active','--quiet','household-video-relocate-stage']).returncode:
            raise RuntimeError('initial_staging_not_complete')
        status('waiting_for_staging',stage=stage);time.sleep(10)
    status('finishing_source_operations')
    subprocess.run(ssh+[shlex.join(['systemd-run','--unit=household-video-relocate-freeze','--collect',
        '--property=Type=exec','--property=TimeoutStopSec=infinity','/usr/bin/python3',cfg['freeze_script']])],check=True)
    while True:
        value=remote("import json,pathlib; p=pathlib.Path('/var/lib/household-video/coordinator-v1/relocation/freeze-status.json');print(p.read_text() if p.exists() else '{}')")
        if value.get('phase')=='closed':break
        status('finishing_source_operations',source=value);time.sleep(5)
    status('copying_closed_delta')
    subprocess.run(['/usr/bin/python3',cfg['pull_script'],'--source-address',cfg['source_address']],check=True)
    # The stage deliberately excludes live SQLite databases. Copy the closed backup now.
    transport=shlex.join(ssh[:-1])
    subprocess.run(['rsync','-a','--protect-args','-e',transport,
        'root@still-fawn.maas:'+str(S/'relocation/queue.sqlite3'),str(S/'relocation/queue.sqlite3')],check=True)
    # Recheck the source fence after the transfer; never infer closure from destination PIDs.
    source=remote("import json,pathlib,subprocess; p=pathlib.Path('/var/lib/household-video/coordinator-v1/relocation/source-closed.json');v=json.loads(p.read_bytes());assert pathlib.Path('/etc/household-video/coordinator-relocated').exists();assert all(subprocess.check_output(['systemctl','show','household-video-'+n+'.service','-p','MainPID','--value'],text=True).strip()=='0' for n in ['chunks','adopter','mac-dispatch','source','index']);print(json.dumps(v))")
    if source!=json.loads((S/'relocation/source-closed.json').read_bytes()):raise ValueError('source_proof_changed')
    status('checking_and_starting_destination')
    subprocess.run(['/usr/bin/python3',cfg['activation_script'],'--controller',cfg['controller_script']],check=True)
    status('active_on_piglet',activation=json.loads((S/'relocation/activated.json').read_bytes()))

if __name__=='__main__':main()
