"""Read the DNS service dependency blocking Daft without changing cluster state."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
from check_api import kubectl_command

if __name__=='__main__':
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    requests={'pods':['get','pods','-l','k8s-app=kube-dns','-o','json'],
        'endpoints':['get','endpointslice','-l','kubernetes.io/service-name=kube-dns','-o','json'],
        'deployment':['get','deployment','coredns','-o','json']}
    def read(item):
        key,args=item
        p=subprocess.run(kubectl_command()+['--request-timeout=10s','-n','kube-system']+args,
            env=env,text=True,capture_output=True,timeout=15)
        data=json.loads(p.stdout) if p.returncode==0 else {'error':p.stderr}
        if key=='pods' and p.returncode==0:data=[{'name':v['metadata']['name'],'node':v['spec'].get('nodeName'),'status':v['status']} for v in data['items']]
        if key=='deployment' and p.returncode==0:data={'replicas':data['spec'].get('replicas'),'status':data.get('status')}
        return key,data
    with ThreadPoolExecutor(max_workers=3) as pool:result=dict(pool.map(read,requests.items()))
    (Path(__file__).parent/'private/cluster-dns.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
