#!/usr/bin/env python3
"""Prove deployed reads reuse saved summaries with all prose assembly forbidden."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from provision_k8s import KUB
from publication_operator import publisher_pod


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases',required=True,type=Path)
    parser.add_argument('--publisher',action='store_true',help='Verify the exact deployed publisher version before reader cutover')
    args=parser.parse_args();os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    assets=[case['asset'] for case in json.loads(args.cases.read_bytes())]
    code='assets='+repr(assets)+'\n'+r'''
import json
from unittest.mock import patch
from video_summary_service import api,reader,identity_narrative,publications
checks=[]
with patch.object(reader,'consolidate',side_effect=AssertionError('read_time_composition_forbidden')) as composer, \
     patch.object(identity_narrative,'resolve_scope',side_effect=AssertionError('read_time_identity_binding_forbidden')) as identity, \
     patch.object(reader,'resolve_scope',side_effect=AssertionError('read_time_identity_binding_forbidden')) as bound_identity, \
     patch.object(publications,'publish',side_effect=AssertionError('read_time_publication_forbidden')) as writer:
 for number,asset in enumerate(assets,1):
  one=api.query_video(asset);two=api.query_video(asset)
  first=one[0] if len(one)==1 else {};second=two[0] if len(two)==1 else {}
  a=first.get('summary_publication',{});b=second.get('summary_publication',{})
  checks.append({'case':number,'passed':a.get('status')==b.get('status')=='current'
      and a.get('payload_sha256')==b.get('payload_sha256') and first.get('summary')==second.get('summary')
      and bool(first.get('summary')),'same_saved_revision':a==b})
 calls={'composer':composer.call_count,'identity_binding':identity.call_count+bound_identity.call_count,'publisher':writer.call_count}
passed=bool(checks) and all(c['passed'] for c in checks) and not any(calls.values())
print(json.dumps({'passed':passed,'checks':checks,'forbidden_calls':calls},indent=2))
raise SystemExit(0 if passed else 1)
'''
    target,container='deploy/video-summary','reader'
    if args.publisher:
        cron=json.loads(subprocess.check_output(KUB+['get','cronjob','video-summary-publisher','-n','video-summary','-o','json']))
        pods=json.loads(subprocess.check_output(KUB+['get','pods','-n','video-summary','-l','app=video-summary-publisher','-o','json']))['items']
        target,_=publisher_pod(cron,pods);container='publisher'
    subprocess.run(KUB+['exec','-i','-n','video-summary',target,'-c',container,'--','python','-'],input=code,text=True,check=True)


if __name__=='__main__':main()
