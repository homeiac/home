#!/usr/bin/env python3
"""Verify the pinned image with the cluster's existing registry pull identity."""
import base64,json,os,subprocess,tempfile
from pathlib import Path
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
kub=['kubectl','--request-timeout=20s']
if os.environ.get('K3S_API'):kub+=['--server='+os.environ['K3S_API']]
r=json.loads(subprocess.check_output(kub+['get','secret','ghcr-credentials','-n','claudecodeui','-o','json']))
import urllib.request
config=json.loads(base64.b64decode(r['data']['.dockerconfigjson']))
credentials=next(value for key,value in config['auths'].items() if 'ghcr.io' in key)
req=urllib.request.Request('https://ghcr.io/token?service=ghcr.io&scope=repository:homeiac/video-summary-service:pull',headers={'Authorization':'Basic '+credentials['auth']})
with urllib.request.urlopen(req,timeout=20) as response:token=json.load(response)['token']
expected='sha256:83fddcba960b6ca020fcf0555f8904385dc6d24372d21864fa6015e08ba63ad3'
req=urllib.request.Request('https://ghcr.io/v2/homeiac/video-summary-service/manifests/'+expected,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.oci.image.index.v1+json'})
with urllib.request.urlopen(req,timeout=20) as response:
    assert response.headers['Docker-Content-Digest']==expected
    print('Verified image digest: '+expected)
