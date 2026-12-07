#!/usr/bin/env python3
"""Run the reviewed saved-narrative upgrade in the exact deployed publisher image."""
import json
import os
from pathlib import Path
import subprocess
from publication_operator import publisher_pod
from provision_k8s import KUB


def main() -> None:
    """Use existing private runtime credentials; never install code or media."""
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    cron=json.loads(subprocess.check_output(KUB+['get','cronjob','video-summary-publisher','-n','video-summary','-o','json']))
    pods=json.loads(subprocess.check_output(KUB+['get','pods','-n','video-summary','-l','app=video-summary-publisher','-o','json']))['items']
    pod,_=publisher_pod(cron,pods)
    subprocess.run(KUB+['exec','-n','video-summary',pod,'-c','publisher','--',
        'python','-m','video_summary_service.publication_upgrade'],check=True)


if __name__=='__main__':main()
