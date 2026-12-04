"""Retain read-only Tempo availability, restarts and resource evidence."""
import json
from pathlib import Path
import subprocess
import time
from rollout_io import seal
from rollout_contract import encoded

def inspect():
    commands = {
        'pods': ['get','pods','-n','monitoring','-l','app=photo-tempo','-o','json'],
        'endpoints': ['get','endpoints','photo-tempo','-n','monitoring','-o','json'],
        'usage': ['top','pods','-n','monitoring','-l','app=photo-tempo'],
        'node': ['get','node','k3s-vm-still-fawn','-o','json'],
        'node_usage': ['top','node','k3s-vm-still-fawn'],
        'node_allocations': ['describe','node','k3s-vm-still-fawn'],
        'events': ['get','events','-n','monitoring','--field-selector','involvedObject.kind=Pod','-o','json'],
    }
    result={'observed':time.time()}
    for name,args in commands.items():
        r=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s',*args],capture_output=True,text=True,timeout=30)
        value=r.stdout
        if name in ('pods','endpoints','node','events') and r.returncode==0:
            value=json.loads(value)
            if name=='events':value['items']=[e for e in value['items'] if e.get('involvedObject',{}).get('name','').startswith('photo-tempo-')]
        result[name]={'exit_code':r.returncode,'value':value,'error':r.stderr}
    root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/rollout/observability'/str(time.time_ns())
    seal(root/'inspection.json',encoded(result))
    print(json.dumps({'root':str(root),'pods':[{'name':p['metadata']['name'],'containers':p['status'].get('containerStatuses')} for p in result.get('pods',{}).get('value',{}).get('items',[])], 'usage':result['usage'],'node_usage':result['node_usage'],'allocations':result['node_allocations']['value'].split('Allocated resources:')[-1]}))

if __name__=='__main__':inspect()
