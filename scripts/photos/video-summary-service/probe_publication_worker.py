#!/usr/bin/env python3
"""Probe live publisher evidence stability and saved outputs before API activation."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from provision_k8s import KUB

p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cases',required=True,type=Path);a=p.parse_args()
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
pods=json.loads(subprocess.check_output(KUB+['get','pods','-n','video-summary','-l','app=video-summary-publisher','-o','json']))['items']
running=[p for p in pods if p['status']['phase']=='Running']
if len(running)!=1:raise SystemExit('Exactly one running publisher pod is required for this read-only probe.')
assets=[c['asset'] for c in json.loads(a.cases.read_bytes())]
code='assets='+repr(assets)+'\n'+r'''
import json
from unittest.mock import patch
from video_summary_service import api,publications,reader
checks=[]
with patch.object(reader,'consolidate',side_effect=AssertionError('composition_forbidden')) as composer, \
     patch.object(publications,'publish',side_effect=AssertionError('publication_forbidden')) as publisher:
 for number,asset in enumerate(assets,1):
  one=api.query_inputs(asset);two=api.query_inputs(asset)
  stable=len(one)==len(two)==1 and publications.key(one[0])==publications.key(two[0])
  with api.read_database('8s') as db:publications.apply_saved(db,two)
  row=two[0] if len(two)==1 else {}
  checks.append({'case':number,'stable_fingerprint':stable,'saved_current':row.get('summary_publication',{}).get('status')=='current',
    'has_narrative':bool(row.get('summary'))})
passed=all(c['stable_fingerprint'] and c['saved_current'] and c['has_narrative'] for c in checks)
print(json.dumps({'passed':passed,'checks':checks,'composer_calls':composer.call_count,'publisher_calls':publisher.call_count},indent=2))
raise SystemExit(0 if passed else 1)
'''
subprocess.run(KUB+['exec','-i','-n','video-summary',running[0]['metadata']['name'],'-c','publisher','--','python','-'],input=code,text=True,check=True)
