"""Create or remove only the two isolated Fun-Bedbug face-capacity canaries."""
import argparse
import json
from pathlib import Path
import subprocess

templates = {
    'face-capacity-ml-canary': ('immich-machine-learning-still-fawn', '200m', '400m', '768Mi', '1280Mi'),
    'face-capacity-client-canary': ('immich-face-bridge-pve', '30m', '150m', '128Mi', '384Mi'),
}

def main() -> None:
    """Use the existing pinned images and production resource definitions as templates."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('create', 'clean'))
    parser.add_argument('--stage', choices=('client', 'ml', 'both'), default='both')
    parser.add_argument('--server', help='Existing K3s API endpoint if the default is unreachable')
    args = parser.parse_args()
    base = ['kubectl', '--request-timeout=20s', '--kubeconfig', str(Path.home() / 'kubeconfig'),
            '-n', 'immich-pilot']
    if args.server:
        base.extend(['--server', args.server])
    for name, (template, request, limit, memory, memory_limit) in templates.items():
        if args.stage != 'both' and name != f'face-capacity-{args.stage}-canary':
            continue
        if args.action == 'clean':
            subprocess.run(base + ['delete', 'pod', name, '--ignore-not-found', '--wait=false'], check=True)
            continue
        source = json.loads(subprocess.check_output(base + ['get', 'deploy', template, '-o', 'json']))
        spec = source['spec']['template']['spec']
        spec['nodeSelector']['kubernetes.io/hostname'] = 'k3s-vm-fun-bedbug'
        spec.update(restartPolicy='Never', activeDeadlineSeconds=1500)
        container, = spec['containers']
        container['resources'] = {'requests': {'cpu': request, 'memory': memory},
                                  'limits': {'cpu': limit, 'memory': memory_limit}}
        pod = {'apiVersion': 'v1', 'kind': 'Pod',
               'metadata': {'name': name, 'labels': {'app': name}}, 'spec': spec}
        subprocess.run(base + ['create', '-f', '-'], input=json.dumps(pod), text=True, check=True)

if __name__ == '__main__':
    main()
