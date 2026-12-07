#!/usr/bin/env python3
"""Refresh selected summaries with the existing deployed Kubernetes publisher."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from uuid import UUID
from provision_k8s import KUB
from publication_operator import publisher_pod


def main() -> None:
    """Pass private IDs on stdin; use the already deployed, INSERT-only worker."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases',type=Path,required=True)
    args=parser.parse_args()
    assets=list(dict.fromkeys(str(UUID(c['asset'])) for c in json.loads(args.cases.read_bytes())))
    if not 1<=len(assets)<=20:raise ValueError('selected_refresh_requires_1_to_20_videos')
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    cron=json.loads(subprocess.check_output(KUB+['get','cronjob','video-summary-publisher','-n','video-summary','-o','json']))
    pods=json.loads(subprocess.check_output(KUB+['get','pods','-n','video-summary','-l','app=video-summary-publisher','-o','json']))['items']
    pod,_=publisher_pod(cron,pods)
    subprocess.run(KUB+['exec','-i','-n','video-summary',pod,'-c','publisher','--',
        'python','-m','video_summary_service.publisher','--assets-stdin','--workers','1'],
        input=json.dumps(assets),text=True,check=True)


if __name__=='__main__':main()
