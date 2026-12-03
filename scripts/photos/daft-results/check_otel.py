"""Verify the existing private OTLP endpoint and live collector configuration."""
import json
import os
from pathlib import Path
import subprocess
import urllib.request


def main() -> None:
    env = {**os.environ, 'KUBECONFIG': str(Path.home()/'kubeconfig')}
    def get(kind: str, name: str) -> dict:
        return json.loads(subprocess.check_output(['kubectl', '--request-timeout=20s', '-n', 'monitoring', 'get', kind, name, '-o', 'json'], env=env))
    deployment = get('deployment', 'photo-otel')
    service = get('service', 'photo-otel')
    route = get('ingressroute', 'photo-otel')
    config = get('configmap', 'photo-otel-config')['data']['config.yaml']
    metrics = subprocess.check_output(['kubectl', '--request-timeout=20s', 'get', '--raw',
        '/api/v1/namespaces/monitoring/services/http:photo-otel:8889/proxy/metrics'], env=env, text=True)
    daft_metrics = [line for line in metrics.splitlines() if line.startswith('daft_')]
    endpoint = 'https://photo-otel.app.home.panderosystems.com'
    # Empty valid protobuf messages test protocol/routing without fabricated
    # measurements, photo data, or any deployment changes.
    statuses = {}
    for signal in ('metrics', 'traces', 'logs'):
        request = urllib.request.Request(endpoint+'/v1/'+signal, data=b'', headers={'Content-Type': 'application/x-protobuf'})
        with urllib.request.urlopen(request, timeout=15) as response:
            statuses[signal] = response.status
    result = {'endpoint': endpoint, 'ready_replicas': deployment['status'].get('readyReplicas', 0),
              'ports': service['spec']['ports'], 'routes': route['spec']['routes'],
              'collector_configuration': config, 'empty_otlp_http_status': statuses,
              'received_daft_metrics': daft_metrics}
    root = Path(__file__).resolve().parent/'private'; root.mkdir(exist_ok=True)
    (root/'otel-endpoint.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == '__main__': main()
