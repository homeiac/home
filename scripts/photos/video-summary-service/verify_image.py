#!/usr/bin/env python3
"""Verify the pinned image with the cluster's existing registry pull identity."""
import argparse,base64,json,os,re,subprocess,tempfile
from pathlib import Path
parser=argparse.ArgumentParser(description=__doc__)
manifest=Path(__file__).resolve().parents[3]/'gitops/clusters/homelab/apps/video-summary/deployment.yaml'
parser.add_argument('--reference',default=re.search(r'ghcr.io/homeiac/video-summary-service@(sha256:[a-f0-9]{64})',manifest.read_text())[1])
args=parser.parse_args()
if not re.fullmatch(r'(?:sha256:[a-f0-9]{64}|sha-[a-f0-9]{40})',args.reference):parser.error('expected immutable digest or commit tag')
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
kub=['kubectl','--request-timeout=20s']
if os.environ.get('K3S_API'):kub+=['--server='+os.environ['K3S_API']]
r=json.loads(subprocess.check_output(kub+['get','secret','ghcr-credentials','-n','claudecodeui','-o','json']))
import urllib.request
config=json.loads(base64.b64decode(r['data']['.dockerconfigjson']))
credentials=next(value for key,value in config['auths'].items() if 'ghcr.io' in key)
req=urllib.request.Request('https://ghcr.io/token?service=ghcr.io&scope=repository:homeiac/video-summary-service:pull',headers={'Authorization':'Basic '+credentials['auth']})
with urllib.request.urlopen(req,timeout=20) as response:token=json.load(response)['token']
expected=args.reference
req=urllib.request.Request('https://ghcr.io/v2/homeiac/video-summary-service/manifests/'+expected,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.oci.image.index.v1+json'})
with urllib.request.urlopen(req,timeout=20) as response:
    digest=response.headers['Docker-Content-Digest']
    if expected.startswith('sha256:'):assert digest==expected
    print('Verified image digest: '+digest)
