#!/usr/bin/env python3
"""Read status and logs of a PR-deployed isolated coverage Job; never exec a scan."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from provision_k8s import KUB


def main() -> None:
    """Return native Job evidence without executing or installing any workload."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True)
    args = parser.parse_args()
    if not args.job.startswith('video-summary-coverage-'):
        parser.error('expected a video-summary-coverage- Job')
    os.environ.setdefault('KUBECONFIG', str(Path.home() / 'kubeconfig'))
    job = json.loads(subprocess.check_output(KUB + [
        'get', 'job', args.job, '-n', 'video-summary', '-o', 'json']))
    pods = json.loads(subprocess.check_output(KUB + [
        'get', 'pods', '-n', 'video-summary', '-l', 'job-name=' + args.job, '-o', 'json']))['items']
    print(json.dumps({'job': args.job, 'status': job.get('status'), 'pods': [
        {'name': pod['metadata']['name'], 'status': pod['status'],
         'images': [c['image'] for c in pod['spec']['containers']]} for pod in pods]}, indent=2), flush=True)
    for pod in pods:
        if pod['status']['phase'] in ('Running', 'Succeeded', 'Failed'):
            subprocess.run(KUB + ['logs', '-n', 'video-summary', pod['metadata']['name'],
                                  '-c', 'coverage'], check=True)
    if not job.get('status', {}).get('succeeded'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
