"""Temporarily add one native face detection slot to the live Immich queue."""

import argparse
from pathlib import Path
import subprocess


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preflight', action='store_true', help='Check the native handler without claiming jobs')
    parser.add_argument('--seconds', type=int, default=360)
    args = parser.parse_args()
    if not 300 <= args.seconds <= 600:
        parser.error('trial must run between 300 and 600 seconds, including warmup')
    seconds = 0 if args.preflight else args.seconds
    source = Path(__file__).with_name('immich_detection_trial.mjs').read_text()
    command = ['kubectl', '--kubeconfig', str(Path.home() / 'kubeconfig'),
               '-n', 'immich-pilot', 'exec', '-i', 'deployment/immich-server', '-c', 'main', '--',
               'node', '--input-type=module', '-']
    subprocess.run(command, input=f'const options = {{seconds: {seconds}}};\n' + source,
                   text=True, check=True, timeout=seconds + 130)


if __name__ == '__main__':
    main()
