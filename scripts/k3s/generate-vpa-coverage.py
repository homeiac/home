"""Produce GitOps VPA coverage from workload controllers and check live coverage."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

import yaml


FLEET_LABEL = 'app.kubernetes.io/managed-by'
FLEET_NAME = 'homelab-vpa-coverage'
RECOMMENDER = 'homelab-fleet'
RENDERER = ('claudecodeui', 'Deployment', 'video-rough-still-fawn')
RESOURCE_KINDS = ('deployment,statefulset,daemonset,cronjob,replicaset,rc,job,pod,'
                  'prometheuses.monitoring.coreos.com,alertmanagers.monitoring.coreos.com')
KINDS = {'Deployment', 'StatefulSet', 'DaemonSet', 'CronJob', 'ReplicaSet', 'ReplicationController', 'Job',
         'Prometheus', 'Alertmanager'}


def identity(obj: dict) -> tuple[str, str, str]:
    """Return the namespaced Kubernetes owner key."""
    meta = obj['metadata']
    return meta['namespace'], obj['kind'], meta['name']


def owner(obj: dict) -> tuple[str, str, str] | None:
    """Return the controlling owner, if the object has one."""
    child = next((ref for ref in obj['metadata'].get('ownerReferences', []) if ref.get('controller')), None)
    if child:
        return obj['metadata']['namespace'], child['kind'], child['name']
    return None


def root(obj: dict, resources: dict) -> tuple[str, str, str]:
    """Resolve a ReplicaSet, Job, or other intermediate controller to its source."""
    higher = owner(obj)
    while higher in resources:
        obj = resources[higher]
        higher = owner(obj)
    return identity(obj)


def active_pod(obj: dict) -> bool:
    """Count pods with live or upcoming resource consumption."""
    return obj['kind'] == 'Pod' and obj['status']['phase'] in {'Running', 'Pending'}


def policies(resources: dict, existing: dict) -> tuple[list[dict], dict]:
    """Create one policy per controller with an unambiguous workload selector."""
    result, excluded = [], {}
    for key, obj in sorted(resources.items()):
        ns, kind, name = key
        if kind not in KINDS or owner(obj) in resources or key in existing:
            continue
        if kind == 'Job' and not obj['status'].get('active'):
            continue
        if kind == 'CronJob':
            labels = obj['spec']['jobTemplate']['spec']['template']['metadata'].get('labels', {})
            if not labels or any(
                active_pod(other) and other_key[0] == ns and root(other, resources) != key
                and all(other['metadata'].get('labels', {}).get(label) == value for label, value in labels.items())
                for other_key, other in resources.items()
            ):
                excluded['/'.join(key)] = 'CronJob template needs unique labels'
                continue
        spec = {
            'targetRef': {'apiVersion': obj['apiVersion'], 'kind': kind, 'name': name},
            'recommenders': [{'name': RECOMMENDER}],
            'updatePolicy': {'updateMode': 'Off'},
        }
        if key == RENDERER:
            spec['updatePolicy'] = {'updateMode': 'InPlace', 'minReplicas': 1}
            spec['resourcePolicy'] = {'containerPolicies': [
                {'containerName': '*', 'mode': 'Off'},
                {'containerName': 'worker', 'controlledResources': ['cpu', 'memory'],
                 'controlledValues': 'RequestsOnly',
                 'minAllowed': {'cpu': '500m', 'memory': '1Gi'},
                 'maxAllowed': {'cpu': '2500m', 'memory': '2304Mi'}},
            ]}
        result.append({
            'apiVersion': 'autoscaling.k8s.io/v1', 'kind': 'VerticalPodAutoscaler',
            'metadata': {'namespace': ns, 'name': f'fleet-{kind.lower()}-{name}',
                         'labels': {FLEET_LABEL: FLEET_NAME}},
            'spec': spec,
        })
    return result, excluded


def main() -> None:
    """Read inventory and either generate policies or check deployed coverage."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kubeconfig', type=Path, default=Path.home() / 'kubeconfig')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--planned', type=Path, action='append', default=[])
    parser.add_argument('--check', action='store_true', help='Exit nonzero if any current pod lacks a live policy')
    args = parser.parse_args()
    if args.check and args.output:
        parser.error('--check verifies deployed policies, while --output generates proposed policies')

    def get(kinds: str) -> list[dict]:
        command = ['kubectl', '--kubeconfig', str(args.kubeconfig), 'get', kinds, '-A', '-o', 'json']
        return json.loads(subprocess.check_output(command, timeout=45))['items']

    resources = {identity(obj): obj for obj in get(RESOURCE_KINDS)}
    for path in args.planned:
        for obj in yaml.safe_load_all(path.read_text()):
            if obj and obj['kind'] in KINDS:
                key = identity(obj)
                resources[key] = {**resources.get(key, {}), **obj}
    current = get('vpa')
    deployed, preserved = {}, {}
    for obj in current:
        ns, _, _ = identity(obj)
        ref = obj['spec']['targetRef']
        target = (ns, ref['kind'], ref['name'])
        if target in deployed:
            raise ValueError(f'multiple VPAs match {target}')
        deployed[target] = obj
        if obj['metadata'].get('labels', {}).get(FLEET_LABEL) != FLEET_NAME:
            preserved[target] = obj

    new, excluded = policies(resources, preserved)
    coverage = dict(deployed)
    if args.output:
        args.output.write_text(yaml.safe_dump_all(new, sort_keys=False))
        for obj in new:
            ns, _, _ = identity(obj)
            ref = obj['spec']['targetRef']
            coverage[(ns, ref['kind'], ref['name'])] = obj
    missing = []
    counts: Counter[str] = Counter()
    for pod in filter(active_pod, resources.values()):
        key = root(pod, resources)
        status = coverage.get(key, {}).get('status', {})
        unsupported = next((condition.get('message', 'Unsupported VPA target')
                            for condition in status.get('conditions', [])
                            if condition.get('type') == 'ConfigUnsupported' and condition.get('status') == 'True'), None)
        if key in coverage and not unsupported:
            if status.get('recommendation', {}).get('containerRecommendations'):
                counts['has_recommendation'] += 1
            counts['covered'] += 1
        else:
            missing.append({'pod': '/'.join(identity(pod)), 'target': '/'.join(key),
                            'reason': unsupported or 'No VPA policy'})
            counts['uncovered'] += 1
    print(json.dumps({'new_policy_count': len(new), 'existing_policy_count': len(current),
                      'active_pods': dict(counts), 'uncovered': missing, 'excluded': excluded}, indent=2))
    if args.check and missing:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
