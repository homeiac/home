"""Trial a recognition-aware upload broker without restarting active Daft batches."""

import argparse
import json
from pathlib import Path
import subprocess

import query_video_example  # Load the existing protected host transport.
from start_handoff import remote


RUN = r'''
import hashlib,json,os,pathlib,re,shlex,socket,subprocess,sys,time
p=json.load(sys.stdin)
unit='household-video-face-backfill.service'
persistent='household-face-available-clients-live.service'
trial='household-face-recognition-admission-trial.service'
directory=pathlib.Path('/run/household-face-bridge-fleet')
canonical=directory/'dispatch.sock'
fallback=directory/'dispatch-before-recognition.sock'
candidate=directory/'dispatch-recognition-trial.sock'
def call(*args):
    return subprocess.check_output(args,text=True,timeout=14).strip()
def ping(path):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
        client.settimeout(3)
        client.connect(str(path))
        client.sendall(b'{"ping":true}\n')
        return json.loads(client.makefile('rb').readline(8192))
pid=int(call('systemctl','show',unit,'-p','MainPID','--value'))
if not pid or call('systemctl','is-active',unit)!='active':
    raise ValueError('face_dispatcher_not_active')
state=ping(canonical)
if state.get('fun_target')!='deploy/immich-face-bridge-fun-bedbug':
    raise ValueError('permanent_face_routes_required')
service=pathlib.Path(call('systemctl','show',persistent,'-p','FragmentPath','--value'))
config=service.read_text()
execution=next(line.removeprefix('ExecStart=') for line in config.splitlines() if line.startswith('ExecStart='))
python,broker,*_=shlex.split(execution)
environment=next(line.removeprefix('Environment=') for line in config.splitlines() if line.startswith('Environment=PYTHONPATH='))
runtime=pathlib.Path(broker).parent.parent
action=p['action']
if action=='trial':
    if 'recognition_admission' in state or fallback.exists():
        raise ValueError('recognition_admission_already_staged')
    raw=json.dumps(p['files'],sort_keys=True).encode()
    release=runtime/('recognition-admission-'+hashlib.sha256(raw).hexdigest()[:24]);release.mkdir(mode=0o700,exist_ok=True)
    for name,source in p['files'].items():
        compile(source,name,'exec')
        path=release/name
        if path.exists():
            if path.read_text()!=source:raise ValueError('recognition_admission_release_changed')
        else:
            with path.open('x') as file:file.write(source)
    os.link(canonical,fallback)
    try:
        call('systemd-run','--unit='+trial,'--property=Type=exec','--setenv='+environment,
             '--setenv=FACE_AVAILABLE_SOCKET='+str(candidate),
             '--setenv=FACE_FUN_BEDBUG_TARGET='+state['fun_target'],
             python,str(release/'face_bridge_fleet.py'),'--slots',json.dumps(state['slots'],separators=(',',':')),
             '--recognition-admission')
        for _ in range(26):
            try:
                if ping(candidate).get('recognition_admission',{}).get('available'):break
            except OSError:pass
            time.sleep(.4)
        else:raise ValueError('recognition_queue_observer_unavailable')
        if int(call('systemctl','show',unit,'-p','MainPID','--value'))!=pid:
            raise ValueError('face_dispatcher_pid_changed')
        # Preserve the candidate socket pathname for Python's listener lifecycle.
        switch=directory/'dispatch-recognition-switch.sock'
        os.link(candidate,switch)
        os.replace(switch,canonical)
    except Exception:
        fallback.unlink(missing_ok=True)
        raise
elif action=='rollback':
    old=ping(fallback)
    if old['slots']!=state['slots'] or 'recognition_admission' in old:
        raise ValueError('fallback_route_mismatch')
    os.replace(fallback,canonical)
elif action=='promote':
    proof=p['proof']
    if (proof['pid']!=pid or proof['switched']!=canonical.stat().st_ctime
            or proof['seconds']<240 or not proof['improved']
            or proof['after_saved_per_minute']<=proof['before_saved_per_minute']
            or not state.get('recognition_admission',{}).get('available')):
        raise ValueError('verified_production_speedup_required')
    args=call('systemctl','show',trial,'-p','ExecStart','--value')
    match=re.search(r'argv\[\]=(\S+) (\S+/face_bridge_fleet.py) ',args)
    if not match or match[1]!=python or runtime not in pathlib.Path(match[2]).parents:
        raise ValueError('unexpected_recognition_trial_release')
    if '--recognition-admission' not in execution:
        replacement=execution.replace(broker,match[2],1)+' --recognition-admission'
        new=service.with_suffix('.service.recognition-next')
        new.write_text(config.replace('ExecStart='+execution,'ExecStart='+replacement,1))
        new.chmod(0o644)
        os.replace(new,service)
        call('systemctl','daemon-reload')
    # The pretrial broker has had more than the 200-second client deadline to
    # drain. The trial still serves the advertised socket during this restart.
    if time.time()-proof['switched']<210:
        raise ValueError('previous_broker_still_draining')
    call('systemctl','restart',persistent)
    for _ in range(16):
        installed=ping(canonical)
        if (canonical.stat().st_ctime!=proof['switched']
                and installed.get('recognition_admission',{}).get('available')):
            break
        time.sleep(.35)
    else:raise ValueError('persistent_recognition_broker_not_ready')
elif action=='retire':
    if candidate.exists() and candidate.samefile(canonical):
        raise ValueError('trial_still_owns_the_live_route')
    if call('systemctl','is-active',persistent)!='active':
        raise ValueError('persistent_broker_not_active')
    if candidate.exists() and time.time()-canonical.stat().st_ctime<205:
        # After switching, only already accepted connections can use the trial.
        for _ in range(2):
            sockets=call('ss','-xH','state','established')
            if any(str(candidate) in row.split() for row in sockets.splitlines()):
                raise ValueError('recognition_trial_clients_still_draining')
            time.sleep(1)
    call('systemctl','stop',trial)
    candidate.unlink(missing_ok=True)
    fallback.unlink(missing_ok=True)
state=ping(canonical)
if int(call('systemctl','show',unit,'-p','MainPID','--value'))!=pid:
    raise ValueError('face_dispatcher_pid_changed')
print(json.dumps({'pid':pid,'checked':time.time(),'broker':state,
                  'switched':canonical.stat().st_ctime,'fallback':fallback.exists()}))
'''


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('status', 'trial', 'rollback', 'promote', 'retire'))
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args()
    packet = {'action': args.action}
    if args.action == 'trial':
        root = Path(__file__).resolve().parents[1] / 'mmaction2-library'
        packet['files'] = {name: (root / name).read_text() for name in
                           ('face_bridge_fleet.py', 'face_recognition_admission.py')}
    if args.action == 'promote':
        if args.proof is None:
            parser.error('promotion requires a production throughput proof')
        packet['proof'] = json.loads(args.proof.read_bytes())
    try:
        result = remote('pumped-piglet', RUN, packet)
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.strip()[-900:]) from None
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
