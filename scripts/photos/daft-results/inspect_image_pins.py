"""Verify pushed image digests using the cluster's existing pull credentials.

The existing registry credentials stay in Piglet memory, never on the Mac or
in output. Only registry-confirmed digests become deployment pins.
"""
import argparse
import json
from pathlib import Path
import re
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import remote

CODE=r'''import base64,json,subprocess,sys,urllib.parse,urllib.request,urllib.error
p=json.load(sys.stdin)
cmd=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=10s',
 '-n','claudecodeui','get','secret','ghcr-credentials','-o','json']
secret=json.loads(subprocess.check_output(cmd,timeout=15))
auths=json.loads(base64.b64decode(secret['data']['.dockerconfigjson']))['auths']
auth=next(v for k,v in auths.items() if 'ghcr.io' in k)
basic=auth.get('auth') or base64.b64encode((auth['username']+':'+auth['password']).encode()).decode()
result={}
for accelerator in ('cpu','cuda'):
 name='homeiac/household-video-daft-'+accelerator
 try:
  request=urllib.request.Request('https://ghcr.io/token?'+urllib.parse.urlencode({'service':'ghcr.io','scope':'repository:'+name+':pull'}),headers={'Authorization':'Basic '+basic})
  with urllib.request.urlopen(request,timeout=8) as response:token=json.load(response)['token']
  request=urllib.request.Request('https://ghcr.io/v2/'+name+'/manifests/sha-'+p['revision'],headers={
   'Authorization':'Bearer '+token,'Accept':'application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json'})
  with urllib.request.urlopen(request,timeout=8) as response:
   result[accelerator]={'image':'ghcr.io/'+name+'@'+response.headers['Docker-Content-Digest'],'status':response.status}
 except urllib.error.HTTPError as error:result[accelerator]={'registry_status':error.code}
print(json.dumps(result))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('revision');args=parser.parse_args()
    if not re.fullmatch('[0-9a-f]{40}',args.revision):raise ValueError('immutable_revision_required')
    value=remote('pumped-piglet',CODE,{'revision':args.revision})
    (HERE/'private/image-registry.json').write_text(json.dumps(value,indent=2))
    print(json.dumps(value))
