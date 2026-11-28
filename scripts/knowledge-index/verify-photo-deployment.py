#!/usr/bin/env python3
"""Save read-only photo deployment receipts without inference, media or credentials.

Use before/after a GitOps deployment and compare the aggregate queue counters.
The existing Grafana and serving-capacity readers retain their authentication.
"""
import argparse
import ast
import importlib.util
import json
import os
from pathlib import Path
import plistlib
import re
import runpy
import sqlite3
import subprocess
import time

HERE = Path(__file__).resolve().parent


def command(args):
    """Bound external reads and avoid shell interpolation."""
    return subprocess.check_output(args, text=True, timeout=40)


def kube(kind, namespace, name=None):
    """Read an existing Kubernetes resource as JSON."""
    args = ['kubectl', '--kubeconfig', os.environ.get('KUBECONFIG', str(Path.home() / 'kubeconfig')),
            '--request-timeout=20s', '-n', namespace, 'get', kind]
    if name:
        args.append(name)
    return json.loads(command([*args, '-o', 'json']))


def snapshot():
    """Collect only counts, readiness, revision and model-serving context inventory."""
    result = {'observed_ns': time.time_ns(), 'inference_submitted': False}
    root = Path.home() / 'Library/Application Support/photo-memory-acceptance/library-enrichment'
    with sqlite3.connect('file:' + str(root / 'library.sqlite3') + '?mode=ro', uri=True, timeout=10) as db:
        result['face_jobs'] = dict(db.execute('SELECT status,count(*) FROM jobs GROUP BY status'))
        result['completed_by_backend'] = dict(db.execute("SELECT coalesce(json_extract(outcome,'$.backend'),'legacy-unrecorded'),count(*) FROM jobs WHERE status='complete' GROUP BY 1"))
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='cpu_face_claims'").fetchone():
            result['unexpired_cpu_claims'] = db.execute('SELECT count(*) FROM cpu_face_claims WHERE expires>?', (time.time(),)).fetchone()[0]
        else:
            result['unexpired_cpu_claims'] = 0
    label = 'com.panderosystems.private-photo-library-worker'
    config = plistlib.loads((Path.home() / 'Library/LaunchAgents' / (label + '.plist')).read_bytes())
    state = command(['launchctl', 'print', f'gui/{os.getuid()}/{label}'])
    args = config['ProgramArguments']
    source = Path(args[1]).read_text()
    tree = ast.parse(source)
    constants = {target.id: node.value.value for node in tree.body if isinstance(node, ast.Assign)
                 and isinstance(node.value, ast.Constant) for target in node.targets if isinstance(target, ast.Name)}
    lanes = {}
    for flag, key in [('--mac-slots', 'mac'), ('--rtx-slots', 'rtx')]:
        default = None
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == 'add_argument' and node.args
                    and isinstance(node.args[0], ast.Constant) and node.args[0].value == flag):
                value = next((k.value for k in node.keywords if k.arg == 'default'), None)
                default = value.value if isinstance(value, ast.Constant) else constants.get(value.id) if isinstance(value, ast.Name) else None
        lanes[key] = int(args[args.index(flag) + 1]) if flag in args else default
    result['worker'] = {'running': bool(re.search(r'\bstate = running', state)), 'lanes': lanes,
                        'cpu_canary_activated_by_this_verifier': False}
    spec = importlib.util.spec_from_file_location('photo_slots', HERE.parent / 'perf/inspect-bonsai-capacity.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result['mac_serving'] = module.collect('http://127.0.0.1:19476', Path.home() / 'Library/Application Support/knowledge-index-bonsai/server.key')
    result['flux'] = {}
    for kind, name in [('gitrepository', 'photo-enrichment-preview'), ('kustomization', 'photo-enrichment-preview'), ('kustomization', 'flux-system')]:
        item = kube(kind, 'flux-system', name)
        result['flux'][kind + '/' + name] = dict(uid=item['metadata']['uid'],
            source_branch=item['spec'].get('ref', {}).get('branch'),
            revision=item.get('status', {}).get('lastAppliedRevision', item.get('status', {}).get('artifact', {}).get('revision')),
            conditions=[{k: c.get(k) for k in ('type', 'status', 'reason')} for c in item.get('status', {}).get('conditions', [])])
    result['deployments'] = {}
    for namespace in ('immich-pilot', 'ollama', 'monitoring'):
        for item in kube('deployments', namespace)['items']:
            name = item['metadata']['name']
            if namespace == 'monitoring' and not re.search('grafana|photo-', name):
                continue
            status = item.get('status', {})
            result['deployments'][namespace + '/' + name] = dict(desired=item['spec'].get('replicas', 1), ready=status.get('readyReplicas', 0), updated=status.get('updatedReplicas', 0))
    dashboard = runpy.run_path(str(HERE / 'grafana-dashboard-state.py'))['served_dashboard']()['dashboard']
    result['grafana'] = dict(version=dashboard['version'], panels={str(p['id']): p['title'] for p in dashboard['panels'] if 294 <= p['id'] <= 300})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    result = snapshot()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    args.output.chmod(0o600)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
