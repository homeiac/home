"""Native systemd entrypoint: reconnect a backfill worker to its persistent pod."""
import json
from pathlib import Path
import subprocess
import sys


def main() -> None:
    config=json.loads(Path(sys.argv[1]).read_bytes())
    k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig']
    pods=json.loads(subprocess.check_output(k+['get','pods','-n','claudecodeui',
        '-l','app=video-codex-agent','-o','json'],timeout=20))['items']
    pod=next(p['metadata']['name'] for p in pods if p['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu'
             and p['status']['phase']=='Running')
    # The existing worker's process lock excludes an old exec surviving a lost
    # connection. Its PostgreSQL lease independently protects cross-host work.
    subprocess.run(k+['exec','-n','claudecodeui',pod,'-c','implementer','--']+config['command'],check=True)


if __name__=='__main__':main()
