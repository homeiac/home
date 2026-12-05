"""Start the Mac's existing Daft runtime as a recoverable user LaunchAgent."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess

LABEL = 'com.panderosystems.video-face-backfill-mac'


def main() -> None:
    """Install or verify the one authorized face client on this Mac."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--python',type=Path,required=True)
    parser.add_argument('--slots',type=int,choices=range(1,5),default=1)
    parser.add_argument('--replace',action='store_true',help='Replace only the existing Mac face client')
    args = parser.parse_args()
    worker = Path(__file__).resolve().with_name('run_mac_face_bridge.py')
    runtime = args.python.absolute()
    subprocess.run([str(runtime),'-c','import daft,PIL,sys; assert sys.platform=="darwin"'],check=True)
    agent = Path.home()/'Library/LaunchAgents'/(LABEL+'.plist')
    domain = 'gui/'+str(os.getuid())
    settings = {'Label':LABEL,'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':15,'Nice':10,
                'ProgramArguments':[str(runtime),str(worker)],
                'EnvironmentVariables':{'DAFT_RUNNER':'native','PYTHONUNBUFFERED':'1',
                                        'FACE_MAC_BATCH_SLOTS':str(args.slots),
                                        'PATH':'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'}}
    if agent.exists() and plistlib.loads(agent.read_bytes()) != settings:
        previous = plistlib.loads(agent.read_bytes())
        if not args.replace or previous.get('Label') != LABEL or previous.get('ProgramArguments') != settings['ProgramArguments']:
            raise ValueError('existing_mac_face_agent_config_differs')
        result = subprocess.run(['launchctl','print',f'{domain}/{LABEL}'],capture_output=True)
        if result.returncode == 0:
            subprocess.run(['launchctl','bootout',f'{domain}/{LABEL}'],check=True)
    if not agent.exists() or plistlib.loads(agent.read_bytes()) != settings:
        staged = agent.with_suffix('.staged')
        staged.write_bytes(plistlib.dumps(settings))
        staged.chmod(0o600)
        staged.replace(agent)
    if subprocess.run(['launchctl','print',f'{domain}/{LABEL}'],capture_output=True).returncode:
        subprocess.run(['launchctl','bootstrap',domain,str(agent)],check=True)
    print(json.dumps({'installed':LABEL,'runtime':str(runtime),'slots':args.slots}))


if __name__ == '__main__':
    main()
