"""Recover only finished provider replies without resubmitting requests."""
import argparse
import json
from pathlib import Path
import subprocess

from enrichment_repository import encoded
from rollout_io import seal


INSPECT = r"""
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
pending = []
for folder in sorted(root.glob('*')):
    if (folder/'provider'/'result.json').is_file() and not (folder/'publication.json').exists():
        plan = folder/'plan.json'
        if plan.is_file():
            pending.append(json.loads(plan.read_bytes()))
print(json.dumps(pending))
"""


def main() -> None:
    """Create single-attempt recovery plans bound to existing output paths."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--launch', type=Path, required=True)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    original = json.loads(args.plan.read_bytes())
    launch = json.loads((args.launch / 'deployment.json').read_bytes())
    release = json.loads(args.release.read_bytes())
    command = ['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'-n','claudecodeui']
    uid = subprocess.check_output(command + ['get','pod',launch['pod'],'-o','jsonpath={.metadata.uid}'],
                                  text=True,timeout=10)
    if uid != launch['pod_uid']:
        raise ValueError('replacement_pod_needs_fresh_runtime_check')
    found = json.loads(subprocess.check_output(command + ['exec',launch['pod'],'-c','implementer',
        '--','python3','-c',INSPECT,original['output']], text=True,timeout=10))
    for item in found:
        item.update(release=release, recover_only=True, drain_max_tasks=1)
        seal(args.output / f"{item['claim_id']}.json", encoded(item))
        print(item['claim_id'])


if __name__ == '__main__':
    main()
