#!/usr/bin/env python3
"""Read native cgroup memory peaks and OOM counters for summary batch workloads."""
import json
import os
from pathlib import Path
import subprocess

from provision_k8s import KUB


def main() -> None:
    """Inspect only running publisher/coverage containers; emit no media or secrets."""
    os.environ.setdefault('KUBECONFIG', str(Path.home() / 'kubeconfig'))
    policies = json.loads(subprocess.check_output(KUB + ['get', 'vpa', '-n', 'video-summary',
        '-o', 'json']))['items']
    print(json.dumps({'vpa': [{'name': policy['metadata']['name'],
        'target': policy['spec']['targetRef'], 'mode': policy['spec'].get('updatePolicy'),
        'recommendation': policy.get('status', {}).get('recommendation'),
        'conditions': policy.get('status', {}).get('conditions')} for policy in policies]}), flush=True)
    pods = json.loads(subprocess.check_output(KUB + ['get', 'pods', '-n', 'video-summary',
        '-l', 'app in (video-summary-publisher,video-summary-coverage)', '-o', 'json']))['items']
    code = """
from pathlib import Path
import json
names=('memory.current','memory.peak','memory.max','memory.events')
root=Path('/sys/fs/cgroup')
print(json.dumps({name:(root/name).read_text().strip() if (root/name).is_file() else None for name in names}))
"""
    for pod in pods:
        if pod['status']['phase'] != 'Running':
            continue
        for container in pod['spec']['containers']:
            if container['name'] not in ('publisher', 'coverage'):
                continue
            print(json.dumps({'pod': pod['metadata']['name'], 'container': container['name'],
                'node': pod['spec'].get('nodeName'), 'image': container['image'],
                'resources': container.get('resources')}), flush=True)
            subprocess.run(KUB + ['exec', '-i', '-n', 'video-summary', pod['metadata']['name'],
                '-c', container['name'], '--', 'python', '-'], input=code, text=True, check=True)


if __name__ == '__main__':
    main()
