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
    args = parser.parse_args()
    worker = Path(__file__).resolve().with_name('run_mac_face_bridge.py')
    runtime = args.python.absolute()
    subprocess.run([str(runtime),'-c','import daft,PIL,sys; assert sys.platform=="darwin"'],check=True)
    agent = Path.home()/'Library/LaunchAgents'/(LABEL+'.plist')
    domain = 'gui/'+str(os.getuid())
    settings = {'Label':LABEL,'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':15,'Nice':10,
                'ProgramArguments':[str(runtime),str(worker)],
                'EnvironmentVariables':{'DAFT_RUNNER':'native','PYTHONUNBUFFERED':'1',
                                        'PATH':'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin'}}
    if agent.exists():
        if plistlib.loads(agent.read_bytes()) != settings:
            raise ValueError('existing_mac_face_agent_config_differs')
    else:
        with agent.open('xb') as file:
            file.write(plistlib.dumps(settings))
        agent.chmod(0o600)
    if subprocess.run(['launchctl','print',f'{domain}/{LABEL}'],capture_output=True).returncode:
        subprocess.run(['launchctl','bootstrap',domain,str(agent)],check=True)
    print(json.dumps({'installed':LABEL,'runtime':str(runtime)}))


if __name__ == '__main__':
    main()
