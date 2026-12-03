#!/usr/bin/env python3
"""Generate the VM108-only AMD package repair using the verified maintenance image."""
import hashlib
import json
from pathlib import Path
import urllib.request
import yaml

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
IMAGE='ghcr.io/immich-app/immich-server:v3.4.2@sha256:fc880c1bf665b4aab1e74c15e56ab871225989cd546536e6b77e771869af06bd'

def main():
    """Verify the published image and generate source-bound, reviewable manifests."""
    repository='immich-app/immich-server'
    with urllib.request.urlopen('https://ghcr.io/token?service=ghcr.io&scope=repository:'+repository+':pull',timeout=15) as response:
        token=json.load(response)['token']
    request=urllib.request.Request('https://ghcr.io/v2/'+repository+'/manifests/v3.4.2',headers={
        'Authorization':'Bearer '+token,'Accept':'application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json'})
    with urllib.request.urlopen(request,timeout=15) as response:
        if response.headers['Docker-Content-Digest']!=IMAGE.split('@')[1]:raise ValueError('maintenance_image_changed')
    script=(HERE/'repair-still-amd.sh').read_text()
    pin=hashlib.sha256((IMAGE+script).encode()).hexdigest()[:12]
    name='still-fawn-amd-'+pin
    config={'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':name,'namespace':'gpu-operator'},'immutable':True,'data':{'repair.sh':script}}
    job={'apiVersion':'batch/v1','kind':'Job','metadata':{'name':name,'namespace':'gpu-operator'},'spec':{
        'backoffLimit':0,'template':{'spec':{'nodeSelector':{'kubernetes.io/hostname':'k3s-vm-still-fawn'},
        'restartPolicy':'Never','hostNetwork':True,'dnsPolicy':'ClusterFirstWithHostNet','automountServiceAccountToken':False,
        'containers':[{'name':'repair','image':IMAGE,'command':['bash','-c','exec chroot /host /bin/bash -s < /scripts/repair.sh'],
        'securityContext':{'privileged':True},'resources':{'requests':{'cpu':'100m','memory':'256Mi'},'limits':{'cpu':'1','memory':'1Gi'}},
        'volumeMounts':[{'name':'host','mountPath':'/host','mountPropagation':'HostToContainer'},{'name':'code','mountPath':'/scripts','readOnly':True}]}],
        'volumes':[{'name':'host','hostPath':{'path':'/','type':'Directory'}},{'name':'code','configMap':{'name':name}}]}}}}
    out=ROOT/'gitops/clusters/homelab/apps/photo-enrichment/still-amd-maintenance'
    out.mkdir(exist_ok=True)
    (out/'resources.yaml').write_text(yaml.safe_dump_all([config,job],sort_keys=False))
    (out/'kustomization.yaml').write_text('apiVersion: kustomize.config.k8s.io/v1beta1\nkind: Kustomization\nresources:\n  - resources.yaml\n')
    print(json.dumps({'job':name,'image':IMAGE,'directory':str(out)}))

if __name__=='__main__':main()
