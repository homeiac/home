"""Read scheduler reservations before placing the Daft driver/CPU worker."""
import json
import os
from pathlib import Path
import subprocess
from check_api import kubectl_command

def quantity(value):
    value=str(value)
    for suffix,multiplier in (('Gi',1024**3),('Mi',1024**2),('Ki',1024),('m',.001)):
        if value.endswith(suffix):return float(value[:-len(suffix)])*multiplier
    return float(value)

if __name__=='__main__':
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')};prefix=kubectl_command()+['--request-timeout=15s']
    def get(*args):return json.loads(subprocess.check_output(prefix+list(args)+['-o','json'],env=env,text=True,timeout=20))['items']
    nodes=get('get','nodes');pods=get('get','pods','-A');out=[]
    for node in nodes:
        name=node['metadata']['name'];reservations=[]
        for pod in pods:
            if pod['spec'].get('nodeName')!=name or pod['status']['phase'] in ('Succeeded','Failed'):continue
            usage={}
            for resource in ('cpu','memory'):
                regular=sum(quantity(c.get('resources',{}).get('requests',{}).get(resource,0)) for c in pod['spec']['containers'])
                initial=max([quantity(c.get('resources',{}).get('requests',{}).get(resource,0)) for c in pod['spec'].get('initContainers',[])]+[0])
                usage[resource]=max(regular,initial)
            reservations.append({'pod':pod['metadata']['namespace']+'/'+pod['metadata']['name'],**usage})
        alloc={r:quantity(node['status']['allocatable'][r]) for r in ('cpu','memory')}
        used={r:sum(v[r] for v in reservations) for r in alloc}
        out.append({'node':name,'conditions':node['status']['conditions'],'allocatable':alloc,'reserved':used,
            'unreserved':{r:alloc[r]-used[r] for r in alloc},'pods':reservations})
    (Path(__file__).parent/'private/placement.json').write_text(json.dumps(out,indent=2))
    print(json.dumps([{k:v for k,v in x.items() if k!='pods'} for x in out]))
