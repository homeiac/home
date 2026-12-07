#!/usr/bin/env python3
"""Retire only the old API after a merged PR and live Kubernetes acceptance."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
MANIFEST='gitops/clusters/homelab/apps/video-summary/deployment.yaml'
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import remote

RETIRE=r'''
import datetime,json,subprocess
from pathlib import Path
def run(*args):return subprocess.run(args,check=True,text=True,capture_output=True).stdout.strip()
run('systemctl','is-active','--quiet','video-summary-receipts.timer')
units=('video-summary.socket','video-summary.service')
backup=Path('/var/backups/video-summary-api')/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
paths=[Path('/etc/systemd/system')/unit for unit in units]
for path in paths:
    if path.is_symlink() and str(path.resolve())!='/dev/null':raise ValueError('unexpected_api_unit_symlink')
backup.mkdir(parents=True,mode=0o700)
# Preserve the original unit files before disabling; never read credential files.
for path in paths:
    if path.exists() and not path.is_symlink():
        target=backup/path.name
        target.write_bytes(path.read_bytes());target.chmod(0o600)
run('systemctl','disable','--now',*units)
for path in paths:
    if path.exists() and not path.is_symlink():path.unlink()
run('systemctl','mask',*units)
run('systemctl','daemon-reload')
states={unit:run('systemctl','show',unit,'-p','ActiveState','-p','UnitFileState') for unit in units}
if any('ActiveState=inactive' not in state or 'UnitFileState=masked' not in state for state in states.values()):
    raise ValueError('api_retirement_incomplete')
run('systemctl','is-active','--quiet','video-summary-receipts.timer')
print(json.dumps({'api_units':states,'receipt_timer_active':True,'unit_backup':str(backup)}))
'''


def merged_release(pr: int, expected: str) -> str:
    """Require this exact retirement script and digest to be in a merged PR."""
    state=json.loads(subprocess.check_output(['gh','pr','view',str(pr),'--repo','homeiac/home',
        '--json','state,baseRefName,mergeCommit'],text=True))
    if state['state']!='MERGED' or state['baseRefName']!='master':raise ValueError('merged_master_pr_required')
    revision=state['mergeCommit']['oid']
    subprocess.run(['git','fetch','origin',revision],cwd=ROOT,check=True,capture_output=True)
    relative=Path(__file__).resolve().relative_to(ROOT).as_posix()
    saved=subprocess.check_output(['git','show',revision+':'+relative],cwd=ROOT)
    if saved!=Path(__file__).read_bytes():raise ValueError('retirement_script_differs_from_merged_pr')
    manifest=subprocess.check_output(['git','show',revision+':'+MANIFEST],cwd=ROOT,text=True)
    if manifest.count('image: '+expected)!=2:raise ValueError('merged_manifest_digest_mismatch')
    return revision


def ready_release(expected: str) -> None:
    """Reject incomplete rollouts and stale pods before retiring a listener."""
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    kub=['kubectl','--request-timeout=20s']
    if os.environ.get('K3S_API'):kub+=['--server='+os.environ['K3S_API']]
    def get(*args):return json.loads(subprocess.check_output(kub+['-n','video-summary','get',*args,'-o','json']))
    dep=get('deployment','video-summary')
    spec=dep['spec'];status=dep['status']
    if (status.get('observedGeneration',0)<dep['metadata']['generation'] or
        any(status.get(key)!=spec['replicas'] for key in ('updatedReplicas','readyReplicas','availableReplicas'))):
        raise ValueError('kubernetes_rollout_not_ready')
    containers=spec['template']['spec']['containers']+spec['template']['spec']['initContainers']
    if any(c['image']!=expected for c in containers):raise ValueError('unexpected_deployment_image')
    pods=get('pods','-l','app=video-summary')['items']
    if len(pods)!=spec['replicas']:raise ValueError('old_or_missing_pods')
    for pod in pods:
        statuses=pod['status'].get('containerStatuses',[])
        if (pod['metadata'].get('deletionTimestamp') or not statuses or
            any(not c['ready'] or not c.get('imageID') for c in statuses) or
            any(c['image']!=expected for c in pod['spec']['containers'])):
            raise ValueError('pod_not_current_and_ready')


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pr',required=True,type=int)
    parser.add_argument('--expected-image',required=True)
    parser.add_argument('--cases',required=True,type=Path)
    parser.add_argument('--token-file',required=True,type=Path)
    args=parser.parse_args()
    if not re.fullmatch(r'ghcr.io/homeiac/video-summary-service@sha256:[a-f0-9]{64}',args.expected_image):
        parser.error('expected an immutable service digest')
    revision=merged_release(args.pr,args.expected_image)
    ready_release(args.expected_image)
    # This runs independent DB/source checks, never another serving API.
    checked=subprocess.run([sys.executable,str(HERE/'verify_k8s.py'),'--cases',str(args.cases),
        '--token-file',str(args.token_file)],capture_output=True,text=True,timeout=1800)
    report=json.loads(checked.stdout)
    if checked.returncode or not report.get('passed'):raise ValueError('kubernetes_acceptance_failed')
    ready_release(args.expected_image)
    result=remote('pumped-piglet',RETIRE,{})
    print(json.dumps({'merged_revision':revision,'image':args.expected_image,'acceptance':report,'retirement':result},indent=2))
    return 0


if __name__=='__main__':raise SystemExit(main())
