"""Read the existing PG client image and shell before reusing it for role setup."""
import json
import os
from pathlib import Path
import subprocess
from check_api import kubectl_command

if __name__=='__main__':
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    prefix=kubectl_command()+['--request-timeout=15s','-n','database']
    pod=json.loads(subprocess.check_output(prefix+['get','pod','postgres-postgresql-0','-o','json'],env=env,text=True,timeout=20))
    result={'node':pod['spec']['nodeName'],'images':[{'name':v['name'],'image':v['image'],'image_id':v.get('imageID')} for v in pod['status']['containerStatuses']]}
    run=subprocess.run(prefix+['exec','postgres-postgresql-0','--','/bin/bash','-ec','command -v psql'],env=env,text=True,capture_output=True,timeout=20)
    result['psql']={'exit':run.returncode,'path':run.stdout.strip()}
    (Path(__file__).parent/'private/pg-bootstrap-image.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
