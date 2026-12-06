"""Run bounded, paired face capacity trials without writes to Immich or the backfill.

Create isolated pods with face_capacity_resources.py create. Once ready, run
this command separately with client and ml, then remove only the trial pods
with face_capacity_resources.py clean. Results are stage throughput, measured
with production running concurrently.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

import query_video_example  # Configures the checked-in Piglet SSH transport.
from start_handoff import ssh

REMOTE = r'''
import json
import os
import re
import subprocess
import sys

unit = subprocess.check_output(['systemctl', 'show', 'household-video-face-backfill.service',
                                '-p', 'ExecStart'], text=True)
match = re.search(r'/usr/bin/python3 (\S+)/face_backfill.py (\S+)', unit)
if not match:
    raise ValueError('face_unit_unknown')
trial_code, without_mac = json.load(sys.stdin)
env = dict(os.environ, DAFT_RUNNER='native')
command = ['/var/lib/household-video-daft/venv/bin/python', '-c', trial_code, *match.groups()]
if without_mac:
    command.append('--without-mac')
result = subprocess.run(command, env=env, text=True, capture_output=True, timeout=420)
if result.returncode:
    raise RuntimeError('Canary failed: ' + result.stderr[-1400:])
print(result.stdout)
'''


def main() -> None:
    """Return timings and counts only, keeping media and face records on the host."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('client', 'ml'))
    parser.add_argument('--without-mac', action='store_true',
                        help='Test the Kubernetes client subset when the Mac route is unavailable')
    args = parser.parse_args()
    if args.without_mac and args.stage != 'client':
        parser.error('--without-mac is only valid for the client trial')
    code = Path(__file__).with_name(f'face_capacity_{args.stage}.py').read_text()
    transport = ssh('pumped-piglet')
    transport[1:1] = ['-o', 'ConnectTimeout=15', '-o', 'ServerAliveInterval=10',
                     '-o', 'ServerAliveCountMax=3']
    command = transport + [shlex.join(['/usr/bin/python3', '-c', REMOTE])]
    result = subprocess.run(command, input=json.dumps([code, args.without_mac]), text=True,
                            capture_output=True, timeout=435)
    if result.returncode:
        raise SystemExit(result.stderr[-1700:])
    print(json.dumps(json.loads(result.stdout), indent=2))


if __name__ == '__main__':
    main()
