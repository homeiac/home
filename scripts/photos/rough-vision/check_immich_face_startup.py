"""Read Immich startup configuration and native index progress without writing data."""
import argparse
import json
from pathlib import Path
import subprocess

INDEX_PROGRESS = """
SELECT coalesce(json_agg(progress), '[]'::json) FROM (
    SELECT relid::regclass::text AS relation, phase, blocks_done, blocks_total,
           tuples_done, tuples_total FROM pg_stat_progress_create_index
) progress
"""


def main() -> None:
    """Check live readiness and whether PostgreSQL is still building indexes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-ready', action='store_true')
    parser.add_argument('--startup-threshold', type=int, default=180)
    args = parser.parse_args()
    kubectl = ['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),
               '--request-timeout=12s','-n','immich-pilot']

    def read(*command: str) -> str:
        return subprocess.check_output(kubectl+list(command),text=True,timeout=18)

    service = json.loads(read('get','deployment','immich-server','-o','json'))
    pod_spec = service['spec']['template']['spec']
    main_container = next(container for container in pod_spec['containers'] if container['name']=='main')
    startup = main_container['startupProbe']
    ready = service['status'].get('readyReplicas',0)
    available = service['status'].get('availableReplicas',0)
    current = (service['status'].get('observedGeneration')==service['metadata']['generation']
               and service['status'].get('updatedReplicas',0)==service['spec']['replicas'])
    indexes = json.loads(read('exec','deploy/immich-postgres','--','psql','-qXAt','-v','ON_ERROR_STOP=1',
                              '-U','immich','-d','immich','-c',INDEX_PROGRESS))
    print(json.dumps({'current_deployment_observed':current,'ready':ready,'available':available,
                      'startup_seconds':startup['failureThreshold']*startup['periodSeconds'],
                      'active_index_builds':indexes},indent=2))
    if args.require_ready and not (current and ready and available and startup['failureThreshold']==args.startup_threshold):
        raise SystemExit('Immich is not ready on the expected startup configuration.')


if __name__ == '__main__':
    main()
