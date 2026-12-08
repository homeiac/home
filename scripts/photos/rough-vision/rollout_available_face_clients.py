"""Stage or revert a reversible face bridge dispatch trial without replacing the dispatcher."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

import query_video_example  # Loads the existing protected host transport.
from start_handoff import ssh
from rollout_io import seal
from enrichment_repository import encoded

OLD_BRIDGE = """            with phase('daft.dispatch_immich_client_batch', **{'face.bridge':bridge_node}):
                return immich_frames.distribute_requests(packets,(bridge_node,))"""
NEW_BRIDGE = """            with phase('daft.dispatch_immich_client_batch', **{'face.bridge':bridge_node}) as span:
                from face_bridge_fleet import exchange
                replies = exchange(packets)
                if replies is None:
                    return immich_frames.distribute_requests(packets,(bridge_node,))
                if span is not None:
                    span.set_attribute('face.bridge', replies[0]['bridge'])
                return replies"""

COMMAND = r'''
import hashlib,json,os,pathlib,re,socket,subprocess,sys,time
p=json.load(sys.stdin)
unit='household-video-face-backfill.service'
broker='household-face-available-clients.service'
runtime='/var/lib/household-video-daft/venv/bin/python'
base=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library')
props=subprocess.check_output(['systemctl','show',unit,'-p','MainPID,ExecStart,ActiveState'],text=True)
values=dict(line.split('=',1) for line in props.splitlines() if '=' in line)
match=re.search(r'/usr/bin/python3 (\S+)/face_backfill.py (\S+)',values['ExecStart'])
if values['ActiveState']!='active' or not match:raise ValueError('face_dispatcher_not_running')
pid=int(values['MainPID'])
if os.stat('/proc/self/ns/mnt').st_ino!=os.stat(f'/proc/{pid}/ns/mnt').st_ino:
    raise ValueError('dispatcher_mount_namespace_differs')
original=pathlib.Path(match[1])/'native_faces.py'
digest=lambda raw:hashlib.sha256(raw).hexdigest()
def call(command):
    return subprocess.run(command,check=True,text=True,capture_output=True,timeout=18).stdout
def alive():
    if call(['systemctl','show',unit,'-p','MainPID','--value']).strip()!=str(pid):
        raise ValueError('dispatcher_pid_changed')
def socket_status():
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as connection:
        connection.settimeout(3)
        connection.connect('/run/household-face-bridge-fleet/dispatch.sock')
        connection.sendall(b'{"ping":true}\n')
        return json.loads(connection.makefile('rb').readline(4096))
def mount_active():
    return subprocess.run(['mountpoint','-q',str(original)]).returncode==0
action=p['action']
if action=='stage':
    if mount_active():raise ValueError('face_child_is_already_mounted')
    source=original.read_text()
    if source.count(p['old_bridge'])!=1:raise ValueError('face_child_contract_mismatch')
    native=source.replace(p['old_bridge'],p['new_bridge'])
    revision=digest((source+p['broker']).encode())
    staged=base/'face-bridge-fleet-releases'/revision
    staged.mkdir(mode=0o700,parents=True,exist_ok=True)
    shim=('import runpy, sys\n'
         f'sys.path.insert(0, {str(staged)!r})\n'
         f'runpy.run_path({str(staged/"native_faces.py")!r}, run_name="__main__")\n')
    for name,content in {'native_faces.py':native,'face_bridge_fleet.py':p['broker'],'entry.py':shim}.items():
        compile(content,name,'exec')
        path=staged/name
        if path.exists():
            if path.read_text()!=content:raise ValueError('immutable_face_bridge_release_conflict')
        else:
            with path.open('x') as output:output.write(content)
    alive()
    print(json.dumps({'pid':pid,'root':str(staged),'target':str(original),'policy':p['slots'],
                      'original_sha256':digest(original.read_bytes()),'shim_sha256':digest(shim.encode())}))
else:
    receipt=p['receipt']
    staged=pathlib.Path(receipt['root'])
    if str(original)!=receipt['target']:raise ValueError('face_child_changed')
    mounted=mount_active()
    if digest(original.read_bytes())!=receipt['shim_sha256' if mounted else 'original_sha256']:
        raise ValueError('unexpected_face_child_bytes')
    if action in ('prepare','activate'):
        if not mounted:
            if subprocess.run(['systemctl','is-active','--quiet',broker]).returncode:
                call(['systemd-run','--unit='+broker,'--property=Restart=on-failure',
                      '--property=RestartSec=4','--property=Nice=10',
                      '--setenv=PYTHONPATH='+str(original.parent),runtime,str(staged/'face_bridge_fleet.py'),
                      '--slots',json.dumps(receipt['policy'],separators=(',',':'))])
            for _ in range(25):
                try:
                    info=socket_status()
                    break
                except OSError:
                    time.sleep(.2)
            else:
                raise ValueError('face_bridge_fleet_not_listening')
            if info['slots']!=receipt['policy']:raise ValueError('different_face_bridge_policy_active')
            alive()
            if action=='activate':
                call(['mount','--bind',str(staged/'entry.py'),str(original)])
        if action=='activate' and digest(original.read_bytes())!=receipt['shim_sha256']:
            raise ValueError('face_child_mount_not_active')
    elif action=='promote':
        verification=p['verification']
        if (not mounted or verification.get('pid')!=pid or not verification.get('speedup_verified')
                or verification['trial_saved_per_minute']<=verification['baseline_saved_per_minute']
                or verification['committed_fun_bedbug_frames']<1):
            raise ValueError('committed_frame_speedup_required_for_promotion')
        k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
           '--request-timeout=12s','-n','immich-pilot']
        deployment='immich-face-bridge-fun-bedbug'
        record=json.loads(call(k+['get','deploy',deployment,'-o','json']))
        selector=record['spec']['template']['spec']['nodeSelector']
        if (selector.get('kubernetes.io/hostname')!='k3s-vm-fun-bedbug' or
                record['status'].get('readyReplicas',0)!=1):
            raise ValueError('fun_bedbug_gitops_bridge_not_ready')
        live=base/'face-bridge-fleet-releases'/digest(p['broker'].encode())
        live.mkdir(mode=0o700,parents=True,exist_ok=True)
        def install(path,content):
            if path.exists():
                if path.read_text()!=content:raise ValueError('immutable_face_promotion_conflict')
            else:
                with path.open('x') as output:output.write(content)
        install(live/'face_bridge_fleet.py',p['broker'])
        boot = ("import hashlib, pathlib, subprocess\n"
                f"target=pathlib.Path({str(original)!r})\n"
                "if subprocess.run(['mountpoint','-q',str(target)]).returncode:\n"
                f"    if hashlib.sha256(target.read_bytes()).hexdigest()!={receipt['original_sha256']!r}:\n"
                "        raise ValueError('face_child_mount_source_changed')\n"
                f"    subprocess.run(['mount','--bind',{str(staged/'entry.py')!r},str(target)],check=True)\n")
        compile(boot,'boot_entry.py','exec')
        install(live/'boot_entry.py',boot)
        name='household-face-available-clients-live.service'
        canonical='/run/household-face-bridge-fleet/dispatch.sock'
        slots=json.dumps(receipt['policy'],separators=(',',':'))
        config=(f"[Unit]\nDescription=Next-available Immich face clients\nAfter=network-online.target\n"
                f"Before={unit}\nWants=network-online.target\n"
                "[Service]\nType=simple\nRestart=on-failure\nRestartSec=5\nNice=10\n"
                f"Environment=PYTHONPATH={original.parent}\n"
                "Environment=FACE_AVAILABLE_SOCKET=/run/household-face-bridge-fleet/dispatch-live.sock\n"
                f"Environment=FACE_FUN_BEDBUG_TARGET=deploy/{deployment}\n"
                f"ExecStart={runtime} {live/'face_bridge_fleet.py'} --slots '{slots}' --publish {canonical} "
                "--metrics /var/lib/prometheus/node-exporter/video_face_fun_bedbug.prom\n"
                f"ExecStartPost=/usr/bin/python3 {live/'boot_entry.py'}\n"
                "[Install]\nWantedBy=multi-user.target\n")
        install(pathlib.Path('/etc/systemd/system')/name,config)
        call(['systemctl','daemon-reload'])
        call(['systemctl','enable','--now',name])
        for _ in range(30):
            if socket_status().get('fun_target')=='deploy/'+deployment:break
            time.sleep(.2)
        else:raise ValueError('permanent_face_bridge_socket_not_live')
    elif action=='rollback' and mounted:
        call(['umount',str(original)])
        if digest(original.read_bytes())!=receipt['original_sha256']:raise ValueError('face_child_mount_rollback_failed')
    alive()
    info=None
    try:info=socket_status()
    except OSError:pass
    print(json.dumps({'pid':pid,'mounted':mount_active(),'broker':info,'observed':time.time()}))
'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('stage', 'prepare', 'activate', 'promote', 'rollback', 'status'))
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--verification',type=Path,help='Passing matched-window receipt required for promotion')
    args = parser.parse_args()
    plan = args.output/'release.json'
    broker = Path(__file__).resolve().parents[1]/'mmaction2-library/face_bridge_fleet.py'
    if args.action == 'stage':
        packet = {'action':'stage','broker':broker.read_text(),'old_bridge':OLD_BRIDGE,'new_bridge':NEW_BRIDGE,
                  'slots':{'piglet':3,'still-fawn':3,'pve':3,'mac':3,'fun-bedbug':1}}
    else:
        packet = {'action':args.action,'receipt':json.loads(plan.read_bytes())}
        if args.action == 'promote':
            if not args.verification:
                parser.error('--verification is required for promotion')
            packet.update(broker=broker.read_text(),verification=json.loads(args.verification.read_bytes()))
    command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3','-c',COMMAND])]
    result = subprocess.run(command,input=json.dumps(packet),text=True,capture_output=True,timeout=35)
    if result.returncode:
        raise SystemExit(result.stderr[-900:])
    output = json.loads(result.stdout)
    if args.action == 'stage':
        seal(plan,encoded(output))
    print(json.dumps(output,indent=2))


if __name__ == '__main__':
    main()
