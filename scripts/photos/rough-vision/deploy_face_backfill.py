"""Install the targeted retained-frame backfill without enabling legacy enrichment."""
import argparse
import json
import shlex
from pathlib import Path
import subprocess

import query_video_example  # Adds the existing transport directory.
from start_handoff import ssh

DEPLOY = r'''
import hashlib,json,pathlib,re,subprocess,sys
p=json.load(sys.stdin)
legacy='household-mmaction-faces.service'
unit='household-video-face-backfill.service'
system=pathlib.Path('/etc/systemd/system')
old=(system/legacy).read_text()
match=re.search(r'ExecStart=/usr/bin/python3 (\S+)/(face_library|face_backfill).py (\S+)',old)
if not match:raise ValueError('unrecognized_existing_face_service')
if subprocess.run(['systemctl','is-active','--quiet',legacy]).returncode==0:
 raise ValueError('legacy_face_dispatcher_is_running')
source=pathlib.Path(match[1])
if match[2]=='face_backfill' and source.name.startswith('face-backfill-'):
 backup=(source/'previous-unit.txt').read_text()
 original=re.search(r'ExecStart=/usr/bin/python3 (\S+)/face_library.py (\S+)',backup)
 if not original or original[2]!=match[3]:raise ValueError('legacy_unit_backup_mismatch')
 legacy_stage=(system/legacy).with_suffix('.staged')
 legacy_stage.write_text(backup)
 legacy_stage.replace(system/legacy)
 source=pathlib.Path(original[1])
files={str(f.relative_to(source)):f.read_bytes() for f in source.rglob('*')
       if f.is_file() and '__pycache__' not in f.parts and f.name!='previous-unit.txt'}
for name,value in p['files'].items():
 compile(value,name,'exec')
 files[name]=value.encode()
revision=hashlib.sha256(json.dumps({n:hashlib.sha256(v).hexdigest() for n,v in files.items()},sort_keys=True).encode()).hexdigest()
target=source.parent/('retained-face-'+revision)
if 'mac' in p['bridges'].split(','):
 import socket
 with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as probe:
  probe.settimeout(5)
  probe.connect('/run/household-video-face-mac/bridge.sock')
  probe.sendall(b'{"ping":true}\n')
  response=json.loads(probe.makefile('rb').readline(1024))
  if any(response.get(k)!=v for k,v in {'ok':True,'platform':'darwin','engine':'Daft'}.items()):raise ValueError('mac_daft_not_ready')
path=system/unit
text=f"""[Unit]
Description=Retained video frame face backfill via Daft and Immich
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
ExecStart=/usr/bin/python3 {target}/face_backfill.py {match[3]}
Restart=on-failure
RestartSec=30
Nice=10
Environment=OMP_NUM_THREADS=1
Environment=FACE_BRIDGES={p["bridges"]}
Environment=FACE_CLIENT_SLOTS={p["slots"]}
Environment=FACE_BATCH_ORDER={p["batch_order"]}
KillMode=mixed
TimeoutStopSec=120
[Install]
WantedBy=multi-user.target
"""
if path.exists() and path.read_text()!=text and subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0:
 if not p['replace']:raise ValueError('different_backfill_revision_is_running')
 subprocess.run(['systemctl','stop',unit],check=True)
for name,value in files.items():
 out=target/name
 out.parent.mkdir(parents=True,exist_ok=True)
 if out.exists() and out.read_bytes()!=value:raise ValueError('immutable_release_conflict')
 if not out.exists():out.write_bytes(value)
if path.exists() and path.read_text()!=text:
 (target/'previous-backfill-unit.txt').write_bytes(path.read_bytes())
temporary=path.with_suffix('.staged')
temporary.write_text(text)
temporary.replace(path)
subprocess.run(['systemctl','daemon-reload'],check=True)
if p['start']:
 subprocess.run(['systemctl','enable','--now',unit],capture_output=True,check=True)
state=subprocess.run(['systemctl','is-active',unit],capture_output=True,text=True).stdout.strip()
print(json.dumps({'revision':revision,'unit':unit,'state':state}))
'''


def main() -> None:
    """Install an immutable version and optionally start its systemd service."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--start', action='store_true')
    parser.add_argument('--replace', action='store_true', help='Stop an existing backfill revision before replacing it')
    parser.add_argument('--bridges', default='piglet', choices=['piglet','piglet,still-fawn','piglet,still-fawn,pve','piglet,still-fawn,pve,mac'])
    parser.add_argument('--slots',type=int,choices=range(1,13),default=1)
    parser.add_argument('--batch-order',choices=['default','full'],default='default')
    args = parser.parse_args()
    photos = Path(__file__).resolve().parents[1]
    library = photos/'mmaction2-library'
    files = {name:(library/name).read_text() for name in
             ('face_backfill.py','native_faces.py','source_inputs.py','face_recognition_jobs.py')}
    files['rollout_telemetry.py'] = Path(__file__).with_name('rollout_telemetry.py').read_text()
    for name in ('immich_frames.py','mac_face_transport.py'):
        files['cricket/'+name] = (photos.parent/'knowledge-index/cricket'/name).read_text()
    try:
        command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3','-c',DEPLOY])]
        packet = {'files':files,'start':args.start,'replace':args.replace,
                  'bridges':args.bridges,'slots':args.slots,'batch_order':args.batch_order}
        launch = subprocess.run(command,input=json.dumps(packet),text=True,
                                capture_output=True,check=True,timeout=145)
        result = json.loads(launch.stdout)
    except subprocess.TimeoutExpired:
        raise SystemExit('Deployment timed out. Check service status before retrying.') from None
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'face deployment failed')[-1000:]) from None
    print(json.dumps(result))
    if args.start and result['state'] != 'active':
        raise SystemExit('Face backfill service did not become active.')


if __name__ == '__main__':
    main()
