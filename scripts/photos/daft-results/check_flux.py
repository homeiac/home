"""Read exact Flux source revisions and reconciliation failures."""
import json
import os
from pathlib import Path
import subprocess
from check_api import kubectl_command

if __name__=='__main__':
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    p=subprocess.run(kubectl_command()+['--request-timeout=15s','get','gitrepositories,kustomizations','-A','-o','json'],env=env,capture_output=True,text=True,timeout=20,check=True)
    result=[]
    for item in json.loads(p.stdout)['items']:
        if item['kind']=='GitRepository' or item['metadata']['name'] in ('photo-enrichment-preview','flux-system'):
            result.append({'kind':item['kind'],'namespace':item['metadata']['namespace'],'name':item['metadata']['name'],'spec':item['spec'],'status':{k:v for k,v in item.get('status',{}).items() if k not in ('inventory','snapshots')}})
    (Path(__file__).parent/'private/flux.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
