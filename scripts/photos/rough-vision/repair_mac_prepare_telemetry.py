"""Switch the idle Mac pose-preparation agent to the SQLite handle fix."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess

from rollout_io import pin, seal


def main() -> None:
    """Install a pinned successor, with rollback to the previous agent config."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    label = 'com.panderosystems.video-rough-prepare'
    domain = f'gui/{os.getuid()}'
    plist = Path.home() / 'Library/LaunchAgents' / f'{label}.plist'
    original = plist.read_bytes()
    values = plistlib.loads(original)
    command = values['ProgramArguments']
    if values['Label'] != label or command[4:] != ['--kind','prepare','--owner','rough-mac-prepare-1']:
        raise ValueError('unexpected_mac_worker_config')
    old = Path(command[1]).parent
    config = json.loads(Path(command[3]).read_bytes())
    replacement = Path(__file__).with_name('rollout_telemetry.py')
    for name, expected in config['code_files'].items():
        if Path(name).name != name or pin(old / name) != expected:
            raise ValueError('mac_worker_file_pin')
    if pin(old / replacement.name) == pin(replacement):
        raise ValueError('mac_worker_already_fixed')
    revision = hashlib.sha256(original + replacement.read_bytes()).hexdigest()
    new = old.parent / revision
    new.mkdir(mode=0o700, exist_ok=True)
    for source in old.glob('*.py'):
        selected = replacement if source.name == replacement.name else source
        seal(new / source.name, selected.read_bytes())
    config['code_files'][replacement.name] = pin(replacement)
    seal(new / 'worker-config.json', json.dumps(config, sort_keys=True).encode())
    command[1], command[3] = str(new / 'rollout_worker.py'), str(new / 'worker-config.json')
    values['WorkingDirectory'] = str(new)
    seal(args.output / 'old.plist', original)
    replacement_plist = plistlib.dumps(values)
    seal(args.output / 'new.plist', replacement_plist)
    lock = Path(config['worker_root']) / 'rough-mac-prepare-1' / 'worker.lock'
    with lock.open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        subprocess.run(['launchctl','bootout',f'{domain}/{label}'],check=True)
        try:
            shutil.copyfile(args.output / 'new.plist', plist)
        except BaseException:
            plist.write_bytes(original)
            subprocess.run(['launchctl','bootstrap',domain,str(plist)],check=True)
            raise
    try:
        subprocess.run(['launchctl','bootstrap',domain,str(plist)],check=True)
    except BaseException:
        plist.write_bytes(original)
        subprocess.run(['launchctl','bootstrap',domain,str(plist)],check=True)
        raise
    status = subprocess.check_output(['launchctl','print',f'{domain}/{label}'])
    seal(args.output / 'status.txt', status)
    print(json.dumps({'label':label,'revision':revision,'telemetry_sha256':pin(replacement)}))


if __name__ == '__main__':
    main()
