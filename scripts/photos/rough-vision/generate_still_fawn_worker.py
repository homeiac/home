"""Generate a constrained, authenticated-exec-only renderer on Still-Fawn."""
from pathlib import Path
import yaml

IMAGE = 'python:3.11.15-slim-bookworm@sha256:d29f48a31a8b408ed19272ca1e7b10ebae13b240a27e862d3d4217c528e2e0c3'
NAME = 'video-rough-still-fawn'
NAMESPACE = 'claudecodeui'


def main() -> None:
    """Write the ConfigMap and its Daft worker Deployment."""
    source = Path(__file__).with_name('still_fawn_page.py').read_text()
    objects = [
        {'apiVersion':'v1','kind':'ConfigMap',
         'metadata':{'name':NAME,'namespace':NAMESPACE},'data':{'page.py':source}},
        {'apiVersion':'apps/v1','kind':'Deployment',
         'metadata':{'name':NAME,'namespace':NAMESPACE},
         'spec':{'replicas':1,'selector':{'matchLabels':{'app':NAME}},
                 'template':{'metadata':{'labels':{'app':NAME}},'spec':{
            'nodeSelector':{'kubernetes.io/hostname':'k3s-vm-still-fawn'},
            'automountServiceAccountToken':False,
            'securityContext':{'runAsNonRoot':True,'runAsUser':1001,'runAsGroup':1001,'fsGroup':1001,
                               'seccompProfile':{'type':'RuntimeDefault'}},
            'initContainers':[{
                'name':'install','image':IMAGE,
                'command':['python','-m','pip','install','--disable-pip-version-check','--no-cache-dir',
                           '--only-binary=:all:','--target','/runtime','daft==0.7.26','Pillow==11.1.0'],
                'securityContext':{'allowPrivilegeEscalation':False,'capabilities':{'drop':['ALL']}},
                'volumeMounts':[{'name':'runtime','mountPath':'/runtime'}],
                'resources':{'requests':{'cpu':'100m','memory':'128Mi'},
                             'limits':{'cpu':'1','memory':'512Mi'}}}],
            'containers':[{
                'name':'worker','image':IMAGE,
                'command':['python','-c','import time; time.sleep(10**9)'],
                'env':[{'name':'PYTHONPATH','value':'/runtime'},{'name':'DAFT_NUM_THREADS','value':'1'},
                       {'name':'WORKER_NODE','valueFrom':{'fieldRef':{'fieldPath':'spec.nodeName'}}}],
                'readinessProbe':{'exec':{'command':['test','-r','/runtime/daft/__init__.py']}},
                'securityContext':{'allowPrivilegeEscalation':False,'capabilities':{'drop':['ALL']},
                                   'readOnlyRootFilesystem':True},
                'volumeMounts':[{'name':'runtime','mountPath':'/runtime','readOnly':True},
                                {'name':'code','mountPath':'/code','readOnly':True},
                                {'name':'tmp','mountPath':'/tmp'}],
                # Concurrent Daft execs share the worker's CPU and memory limits.
                'resources':{'requests':{'cpu':'500m','memory':'512Mi'},
                             'limits':{'cpu':'3','memory':'2560Mi'}}}],
            'volumes':[{'name':'runtime','emptyDir':{}},{'name':'tmp','emptyDir':{}},
                       {'name':'code','configMap':{'name':NAME}}],
         }}}}
    ]
    target = Path(__file__).resolve().parents[3] / 'gitops/clusters/homelab/apps/photo-enrichment/still-fawn-rough-worker.yaml'
    target.write_text(yaml.safe_dump_all(objects, sort_keys=False))


if __name__ == '__main__':
    main()
