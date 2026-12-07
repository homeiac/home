#!/usr/bin/env python3
"""Retire one outdated publication Job after its replacement is merged and applied.

No Job is created manually. The native CronJob starts the next scheduled batch;
immutable saved revisions survive termination and are reused by compatible code.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from provision_k8s import KUB

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MANIFEST = 'gitops/clusters/homelab/apps/video-summary/publisher.yaml'
CRON = 'video-summary-publisher'
IMAGE = r'ghcr\.io/homeiac/video-summary-service@sha256:[0-9a-f]{64}'


def rendered_cron(text: str) -> dict:
    """Read kubectl's separate JSON documents as well as a native List object."""
    items = []
    decoder = json.JSONDecoder()
    while text.strip():
        document, end = decoder.raw_decode(text.lstrip())
        text = text.lstrip()[end:]
        items.extend(document.get('items', [document]))
    matches = [item for item in items if item.get('kind') == 'CronJob'
               and item.get('metadata', {}).get('name') == CRON
               and item['metadata'].get('namespace') == 'video-summary']
    if len(matches) != 1:
        raise ValueError('expected_one_reviewed_cronjob')
    return matches[0]


def merged_release(pr: int, expected: str) -> tuple[str, dict]:
    """Require the exact operator and replacement digest in a merged master PR."""
    state = json.loads(subprocess.check_output(['gh', 'pr', 'view', str(pr), '--repo',
        'homeiac/home', '--json', 'state,baseRefName,mergeCommit'], text=True))
    if state['state'] != 'MERGED' or state['baseRefName'] != 'master':
        raise ValueError('merged_master_pr_required')
    revision = state['mergeCommit']['oid']
    subprocess.run(['git', 'fetch', 'origin', revision], cwd=ROOT, check=True, capture_output=True)
    relative = Path(__file__).resolve().relative_to(ROOT).as_posix()
    saved = subprocess.check_output(['git', 'show', revision + ':' + relative], cwd=ROOT)
    if saved != Path(__file__).read_bytes():
        raise ValueError('operator_differs_from_merged_pr')
    manifest = subprocess.check_output(['git', 'show', revision + ':' + MANIFEST], cwd=ROOT, text=True)
    if manifest.count('image: ' + expected) != 2:
        raise ValueError('merged_publisher_image_mismatch')
    cron = rendered_cron(subprocess.check_output(KUB + ['create', '--dry-run=client',
        '--validate=false', '-f', '-', '-o', 'json'], input=manifest, text=True))
    return revision, cron


def reviewed_template(cron: dict, reviewed: dict) -> None:
    """Compare the complete reviewed spec, allowing only native API defaults."""
    defaults = {'dnsPolicy': 'ClusterFirst', 'schedulerName': 'default-scheduler',
                'terminationGracePeriodSeconds': 30, 'imagePullPolicy': 'IfNotPresent',
                'terminationMessagePath': '/dev/termination-log',
                'terminationMessagePolicy': 'File', 'defaultMode': 420}
    def matches(actual, expected):
        if isinstance(expected, dict):
            return (isinstance(actual, dict)
                and all(k in actual and matches(actual[k], v) for k, v in expected.items())
                and all(k in expected or (k in defaults and actual[k] == defaults[k]) for k in actual))
        if isinstance(expected, list):
            return (isinstance(actual, list) and len(actual) == len(expected)
                and all(matches(a, e) for a, e in zip(actual, expected)))
        return actual == expected
    actual = cron['spec']['jobTemplate']['spec']['template']['spec']
    expected = reviewed['spec']['jobTemplate']['spec']['template']['spec']
    if not matches(actual, expected):
        raise ValueError('live_template_differs_from_reviewed_spec')


def image_matches(template: dict, expected: str) -> bool:
    """Reject sidecars or unexpected init containers, not just a first image."""
    spec = template['spec']
    return ([(c['name'], c['image']) for c in spec['containers']] == [('publisher', expected)]
        and [(c['name'], c['image']) for c in spec.get('initContainers', [])] == [('private-config', expected)]
        and template.get('metadata', {}).get('labels', {}).get('app') == 'video-summary-publisher')


def delete_options(cron: dict, job: dict, old: str, expected: str) -> dict:
    """Bind deletion to this old Job's UID/version and the current owning CronJob."""
    if old == expected or not image_matches(cron['spec']['jobTemplate']['spec']['template'], expected):
        raise ValueError('replacement_template_not_applied')
    if (cron['metadata'].get('deletionTimestamp') or cron['spec'].get('suspend')
            or cron['spec'].get('concurrencyPolicy') != 'Forbid'):
        raise ValueError('native_scheduler_not_ready')
    meta = job['metadata']
    owner = next((ref for ref in meta.get('ownerReferences', []) if ref.get('controller')), {})
    if (owner.get('kind'), owner.get('name'), owner.get('uid')) != ('CronJob', CRON, cron['metadata']['uid']):
        raise ValueError('job_has_different_owner')
    if not re.fullmatch(CRON + r'-[0-9]+', meta['name']):
        raise ValueError('unexpected_job_name')
    if not image_matches(job['spec']['template'], old):
        raise ValueError('job_is_not_expected_old_publisher')
    status = job.get('status', {})
    if (meta.get('deletionTimestamp') or not status.get('active') or status.get('completionTime')
            or any(c.get('type') in ('Complete', 'Failed') and c.get('status') == 'True'
                   for c in status.get('conditions', []))):
        raise ValueError('job_is_not_active')
    return {'apiVersion': 'v1', 'kind': 'DeleteOptions', 'propagationPolicy': 'Foreground',
            'preconditions': {'uid': meta['uid'], 'resourceVersion': meta['resourceVersion']}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pr', type=int, required=True)
    parser.add_argument('--job', required=True)
    parser.add_argument('--from-image', required=True)
    parser.add_argument('--expected-image', required=True)
    args = parser.parse_args()
    if not re.fullmatch(CRON + r'-[0-9]+', args.job):
        parser.error('expected a native publication CronJob child')
    if not all(re.fullmatch(IMAGE, value) for value in (args.from_image, args.expected_image)):
        parser.error('expected immutable service image digests')
    os.environ.setdefault('KUBECONFIG', str(Path.home() / 'kubeconfig'))
    revision, reviewed = merged_release(args.pr, args.expected_image)
    def get(kind: str, name: str) -> dict:
        return json.loads(subprocess.check_output(KUB + ['get', kind, name, '-n', 'video-summary', '-o', 'json']))
    cron = get('cronjob', CRON)
    reviewed_template(cron, reviewed)
    job = get('job', args.job)
    delete_options(cron, job, args.from_image, args.expected_image)
    # Retain native attempt logs in the operator receipt before GC removes pods.
    pods = json.loads(subprocess.check_output(KUB + ['get', 'pods', '-n', 'video-summary',
        '-l', 'job-name=' + args.job, '-o', 'json']))['items']
    for pod in pods:
        if not any(ref.get('uid') == job['metadata']['uid'] and ref.get('kind') == 'Job'
                   for ref in pod['metadata'].get('ownerReferences', [])):
            raise ValueError('pod_owner_changed')
        status = next((c for c in pod['status'].get('containerStatuses', []) if c['name'] == 'publisher'), {})
        if any(key in status.get('state', {}) for key in ('running', 'terminated')):
            logs = subprocess.check_output(KUB + ['logs', '-n', 'video-summary', pod['metadata']['name'],
                '-c', 'publisher', '--timestamps'], text=True)
            print(json.dumps({'prior_attempt_pod': pod['metadata']['name'], 'logs': logs}), flush=True)
    current = get('job', args.job)
    if current['metadata']['uid'] != job['metadata']['uid']:
        raise ValueError('job_identity_changed')
    cron = get('cronjob', CRON)
    reviewed_template(cron, reviewed)
    options = delete_options(cron, current, args.from_image, args.expected_image)
    print(json.dumps({'merged_revision': revision, 'job': args.job,
        'preconditions': options['preconditions'], 'from_image': args.from_image,
        'expected_image': args.expected_image, 'action': 'retire_outdated_publication_job'}), flush=True)
    subprocess.run(KUB + ['delete', '--raw', '/apis/batch/v1/namespaces/video-summary/jobs/' + args.job,
        '-f', '-'], input=json.dumps(options), text=True, check=True, capture_output=True)
    subprocess.run(KUB + ['wait', '--for=delete', 'job/' + args.job, '-n', 'video-summary', '--timeout=90s'], check=True)
    print(json.dumps({'retired': args.job, 'next_batch': 'native_cron_schedule',
                      'saved_revisions': 'retained'}), flush=True)


if __name__ == '__main__':
    main()
