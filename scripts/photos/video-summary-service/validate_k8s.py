#!/usr/bin/env python3
"""Render the Flux app and perform admission validation without persisting resources."""
import os,subprocess
from pathlib import Path
from provision_k8s import KUB
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
root=Path(__file__).resolve().parents[3]
rendered=subprocess.check_output(['kubectl','kustomize',str(root/'gitops/clusters/homelab/apps/video-summary')],text=True)
subprocess.run(KUB+['apply','--dry-run=server','-f','-'],input=rendered,text=True,check=True)
