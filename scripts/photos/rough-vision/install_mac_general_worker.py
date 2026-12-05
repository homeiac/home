"""Start an independent general Daft worker using the Mac's existing sign-in."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
from uuid import uuid4

from enrichment_repository import encoded
from rollout_io import seal


def main() -> None:
    """Freeze the worker files and install a new user LaunchAgent."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--slot', default=1, type=int)
    parser.add_argument('--worker-plan',type=Path,help='Install an explicitly scoped backfill plan under a separate service')
    args = parser.parse_args()
    config = json.loads(args.plan.read_bytes())['transport_config']
    release = json.loads(args.release.read_bytes())
    runtime = Path(config['mps_runtime'])
    state = runtime.parent/'rough-vision'/'general-library'
    supplied=json.loads(args.worker_plan.read_bytes()) if args.worker_plan else None
    if supplied and (not supplied.get('backfill_fleet') or supplied['physical_host']!='Mac'
                     or not supplied['profile'].startswith('general-gps-backfill-')):
        raise ValueError('scoped_mac_backfill_plan_required')
    agent = f'com.panderosystems.video-backfill-mac-{args.slot}' if supplied else f'com.panderosystems.video-general-mac-{args.slot}'
    domain = f'gui/{os.getuid()}'
    loaded=subprocess.run(['launchctl','print',f'{domain}/{agent}'],capture_output=True).returncode==0
    if loaded and not supplied:
        raise ValueError('general_mac_slot_already_loaded')
    source = Path(__file__).resolve().parent
    repo = source.parents[2]
    paths = {f'scripts/photos/rough-vision/{name}':source/name for name in (
        'general_scale_worker.py','enrichment_client.py','enrichment_repository.py',
        'general_scale_telemetry.py','rollout_io.py','rollout_contract.py',
        'rollout_telemetry.py','subscription_adapter.py','run_backfill_fleet.py',
    )}
    for name in ('scripts/photos/server-migration/start_handoff.py','proxmox/inventory.txt'):
        paths[name] = repo/name
    files = {name:path.read_bytes() for name,path in paths.items()}
    new = state/'releases'/hashlib.sha256(encoded({
        name:hashlib.sha256(raw).hexdigest() for name,raw in files.items()
    })).hexdigest()
    for name,raw in files.items():
        seal(new/name,raw)
    kind, owner = 'general_chunk', supplied['owner'] if supplied else f'rough-mac-library-{args.slot}'
    root = Path(supplied['output']) if supplied else state/'workers'/owner
    attempt = str(uuid4())
    plan = root/'plans'/f'{attempt}.json'
    seal(plan, encoded(supplied or {'config':config,'release':release,'owner':owner,'physical_host':'Mac',
                        'profile':'general-daft-library-v1','kind':kind,
                        'claim_id':attempt,'output':str(root/'attempts'/attempt),
                        'drain_max_tasks':None,'admit_native_when_empty':True}))
    cli = shutil.which('codex')
    if cli is None:
        raise ValueError('existing_codex_cli_required')
    values = {'Label':agent, 'RunAtLoad':True, 'KeepAlive':True, 'ThrottleInterval':15,
              'ProgramArguments':[str(runtime/'venv/bin/python'),
                 str(new/'scripts/photos/rough-vision/general_scale_worker.py'),str(plan)],
              'EnvironmentVariables':{'PATH':str(Path(cli).parent)+':/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin',
                                      'PYTHONPATH':str(runtime.parent/'rough-vision/rollout/otel-site')},
              'StandardOutPath':str(root/'worker.stdout.log'),
              'StandardErrorPath':str(root/'worker.stderr.log'), 'Nice':10}
    plist = Path.home()/'Library/LaunchAgents'/f'{agent}.plist'
    if supplied and loaded and plist.exists():
        prior=plistlib.loads(plist.read_bytes())
        old_args=prior['ProgramArguments']
        if old_args[:2]!=values['ProgramArguments'][:2] or json.loads(Path(old_args[2]).read_bytes())!=supplied:
            raise ValueError('active_backfill_service_revision_changed_requires_drain')
        status=subprocess.check_output(['launchctl','print',f'{domain}/{agent}'])
        seal(args.output/'status.txt',status)
        result={'agent':agent,'owner':owner,'plan':old_args[2],'root':str(root)}
        seal(args.output/'launch.json',encoded(result));print(json.dumps(result));return
    if plist.exists():
        raise ValueError('inspect_existing_general_mac_plist')
    seal(plist,plistlib.dumps(values))
    subprocess.run(['launchctl','bootstrap',domain,str(plist)],check=True)
    status = subprocess.check_output(['launchctl','print',f'{domain}/{agent}'])
    seal(args.output/'status.txt',status)
    result = {'agent':agent,'owner':owner,'plan':str(plan),'root':str(root)}
    seal(args.output/'launch.json',encoded(result))
    print(json.dumps(result))


if __name__ == '__main__':
    main()
