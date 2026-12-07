"""Select the exact running publisher image for operator verification commands."""
import re


def publisher_pod(cron: dict, pods: list[dict]) -> tuple[str, str]:
    """Require one ready, non-terminating named container at the pinned digest."""
    containers = cron['spec']['jobTemplate']['spec']['template']['spec']['containers']
    expected = next(c['image'] for c in containers if c['name'] == 'publisher')
    if not re.fullmatch(r'ghcr\.io/homeiac/video-summary-service@sha256:[0-9a-f]{64}', expected):
        raise ValueError('publisher_requires_immutable_image')
    digest = expected.split('@')[1]
    matches = []
    for pod in pods:
        if pod['metadata'].get('deletionTimestamp') or pod.get('status', {}).get('phase') != 'Running':
            continue
        spec = next((c for c in pod['spec']['containers'] if c['name'] == 'publisher'), {})
        state = next((c for c in pod['status'].get('containerStatuses', []) if c['name'] == 'publisher'), {})
        if (spec.get('image') == expected and state.get('ready')
                and 'running' in state.get('state', {})
                and state.get('imageID', '').endswith('@' + digest)):
            matches.append(pod['metadata']['name'])
    if len(matches) != 1:
        raise ValueError('exactly_one_current_ready_publisher_required')
    return matches[0], expected
