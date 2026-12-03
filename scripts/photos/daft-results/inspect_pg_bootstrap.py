"""Read the existing PG client image and shell before reusing it for role setup."""
import json
import os
from pathlib import Path
import subprocess
import yaml
from check_api import kubectl_command

if __name__=='__main__':
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    prefix=kubectl_command()+['--request-timeout=15s','-n','database']
    pod=json.loads(subprocess.check_output(prefix+['get','pod','postgres-postgresql-0','-o','json'],env=env,text=True,timeout=20))
    result={'node':pod['spec']['nodeName'],'images':[{'name':v['name'],'image':v['image'],'image_id':v.get('imageID')} for v in pod['status']['containerStatuses']]}
    run=subprocess.run(prefix+['exec','postgres-postgresql-0','--','/bin/bash','-ec','command -v psql'],env=env,text=True,capture_output=True,timeout=20)
    result['psql']={'exit':run.returncode,'path':run.stdout.strip()}
    resources=Path(__file__).resolve().parents[3]/'gitops/clusters/homelab/apps/photo-enrichment/daft/resources.yaml'
    jobs=[doc for doc in yaml.safe_load_all(resources.read_text()) if doc['kind']=='Job' and doc['metadata']['namespace']=='database']
    for job in jobs:
        name=job['metadata']['name']
        p=subprocess.run(prefix+['get','job',name,'-o','json'],env=env,text=True,capture_output=True,timeout=20)
        result['bootstrap_job']={'name':name,'exit':p.returncode,'status':json.loads(p.stdout).get('status') if p.returncode==0 else p.stderr}
        p=subprocess.run(prefix+['logs','job/'+name,'--tail=8'],env=env,text=True,capture_output=True,timeout=20)
        result['bootstrap_log']={'exit':p.returncode,'text':p.stdout,'error':p.stderr}
    (Path(__file__).parent/'private/pg-bootstrap-image.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
