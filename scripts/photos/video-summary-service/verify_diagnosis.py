#!/usr/bin/env python3
"""Verify diagnosis on saved data, locally in the reader pod or through its API."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from diagnose_video import html_manifest, request
from provision_k8s import KUB
from video_summary_service.diagnosis import CHECKS

PROBE = '''
import json,sys,types
from unittest.mock import patch
packet=json.load(sys.stdin)
identity=types.ModuleType('video_summary_service.identity_narrative')
identity.__package__='video_summary_service'
sys.modules[identity.__name__]=identity
exec(compile(packet['identity_source'],'identity-read-probe.py','exec'),identity.__dict__)
module=types.ModuleType('video_summary_service.diagnosis')
module.__package__='video_summary_service'
sys.modules[module.__name__]=module
exec(compile(packet['source'],'diagnosis-read-probe.py','exec'),module.__dict__)
from video_summary_service import reader,publications
with patch.object(reader,'consolidate',side_effect=AssertionError('composition_forbidden')), \\
     patch.object(publications,'publish',side_effect=AssertionError('publication_forbidden')):
 report=module.run(packet['asset'],packet['checks'],packet.get('artifact'))
print(json.dumps(report))
'''


def main() -> None:
    """Exercise NL registration and deterministic replay, or preflight read access."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset',required=True)
    parser.add_argument('--html',type=Path)
    parser.add_argument('--local-read-probe',action='store_true',
        help='Run candidate classifier in memory inside the existing reader; no code install or registry write')
    args=parser.parse_args()
    manifest=html_manifest(args.html,args.asset) if args.html else None
    if args.local_read_probe:
        os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
        packet={'asset':args.asset,'checks':list(CHECKS),'artifact':manifest,
                'source':Path(__file__).with_name('video_summary_service').joinpath('diagnosis.py').read_text(),
                'identity_source':Path(__file__).with_name('video_summary_service').joinpath('identity_narrative.py').read_text()}
        result=subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader',
            '--','python','-c',PROBE],input=json.dumps(packet),capture_output=True,text=True,timeout=90)
        if result.returncode:
            raise SystemExit('Read-only pod probe failed: '+result.stderr[-1000:])
        print(json.dumps(json.loads(result.stdout),indent=2))
        return
    query='Diagnose missing face boxes, person names, location, actions, poses and transcript for video '+args.asset
    body={'query':query}
    if manifest:body['artifact']=manifest
    first=request(body)
    if first.get('category')!='diagnosis' or first.get('status')!='supported':
        raise ValueError('diagnosis_plan_not_supported')
    replay={'query_id':first['query_id'],'revision':first['revision'],'params':first['params']}
    if manifest:replay['artifact']=manifest
    second=request(replay,'/v1/query')
    if (second.get('execution_model_calls')!='none' or second.get('category')!='diagnosis'
            or second.get('query_id')!=first['query_id'] or second.get('revision')!=first['revision']):
        raise ValueError('diagnosis_replay_contract')
    print(json.dumps({'query_id':first['query_id'],'revision':first['revision'],
                     'params':first['params'],'replay_model_calls':second['execution_model_calls'],
                     'results':second['results']},indent=2))


if __name__=='__main__':main()
