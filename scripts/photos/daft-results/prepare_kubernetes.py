"""Generate Flux IaC around the verified, unmodified official Daft chart."""
from pathlib import Path
import hashlib
import shutil
import json
import re

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DEST = ROOT / "gitops/clusters/homelab/apps/photo-enrichment/daft"


def main() -> None:
    """Produce reviewable chart configuration and its source-bound job bundle."""
    policy = json.loads((HERE.parent / "workload-policy.json").read_text())
    replicas = int(policy["legacy_enrichment_enabled"])
    DEST.mkdir(exist_ok=True)
    images=json.loads((HERE/'image-pins.json').read_text())
    for accelerator in ('cpu','cuda'):
        if not re.fullmatch(r'ghcr\.io/homeiac/household-video-daft-'+accelerator+r'@sha256:[0-9a-f]{64}',images[accelerator]):
            raise ValueError('immutable_worker_image_required')
    files = ["video_job.py", "kubernetes_bootstrap.sh", "gpu_video.py", "display_geometry.py", "video_inputs.py", "pg_results.py", "progress_metrics.py"]
    pin = hashlib.sha256(b"".join((HERE / name).read_bytes() for name in files)).hexdigest()[:12]
    bundle = "household-video-daft-" + pin
    for name in files:
        shutil.copyfile(HERE / name, DEST / name)
    env = [
        {"name":"NODE_NAME","valueFrom":{"fieldRef":{"fieldPath":"spec.nodeName"}}},
        {"name":"OTEL_RESOURCE_ATTRIBUTES","value":"host.name=$(NODE_NAME),workload.backend=$(NODE_NAME)/cpu"},
        {"name": "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT", "value": "http://photo-otel.monitoring.svc.cluster.local:4318/v1/metrics"},
        {"name": "OTEL_EXPORTER_OTLP_PROTOCOL", "value": "http/protobuf"},
        {"name": "OTEL_SERVICE_NAME", "value": "household-video-daft"},
        {"name": "DO_NOT_TRACK", "value": "true"},
        {"name": "RAY_USAGE_STATS_ENABLED", "value": "0"},
        {"name": "OMP_NUM_THREADS", "value": "1"},
        {"name": "OPENBLAS_NUM_THREADS", "value": "1"},
    ]
    values = {
        "fullnameOverride": "household-video-daft", "distributed": True,
        "image": images['cpu'],
        "monitoring": {"enabled": False},
        "head": {"nodeSelector": {"kubernetes.io/hostname": "k3s-vm-pumped-piglet-gpu"}, "env": env,
                 "resources": {"requests": {"cpu": "500m", "memory": "2Gi"}, "limits": {"memory": "3Gi"}}},
        "worker": {"replicas": replicas, "env": env,
                   "resources": {"requests": {"cpu": "1", "memory": "1Gi"}, "limits": {"memory": "4Gi"}}},
        "job": {"command": ["/bin/bash", "/bundle/kubernetes_bootstrap.sh"],
                "restartPolicy": "OnFailure", "activeDeadlineSeconds": None,
                "backoffLimit": 6,
                "env": env,
                "resources": {"requests": {"cpu": "250m", "memory": "1Gi"}, "limits": {"memory": "4Gi"}},
                "volumeMounts": [{"name": name, "mountPath": "/" + name, "readOnly": True} for name in ("bundle", "credentials", "hostkeys")]},
    }
    volumes = [
        {"name": "bundle", "configMap": {"name": bundle}},
        {"name": "credentials", "secret": {"secretName": "proxmox-ssh-key", "defaultMode": 292}},
        {"name": "hostkeys", "configMap": {"name": "video-codex-hostkeys"}},
    ]
    values['job']['env']=env+[
        {'name':'PGHOST','value':'postgres-postgresql.database.svc.cluster.local'},
        {'name':'PGDATABASE','value':'photo_enrichment'},
        {'name':'PGUSER','value':'household_video_daft'},
        {'name':'PGPASSWORD','valueFrom':{'secretKeyRef':{'name':'household-video-daft-pg','key':'password'}}},
    ]
    driver_env=values['job']['env']+[
        {'name':'DAFT_GPU_IMAGE','value':images['cuda']},
        {'name':'RAY_ADDRESS','value':'ray://household-video-daft-head.claudecodeui.svc.cluster.local:10001'}]
    values['job']['command']=['python','-c','import av,daft,psycopg,ray; print(daft.__version__,av.__version__,ray.__version__)']
    values['job']['env']=env
    values['job']['volumeMounts']=[]
    # Still's kubelet/API and Ray worker are unreachable (Ready=Unknown).
    # Keep its physical hardware repair independent of this workload's flow.
    healthy_affinity={'nodeAffinity':{
        'requiredDuringSchedulingIgnoredDuringExecution':{'nodeSelectorTerms':[{'matchExpressions':[
            {'key':'kubernetes.io/hostname','operator':'NotIn','values':['k3s-vm-still-fawn']}]}]},
        'preferredDuringSchedulingIgnoredDuringExecution':[{'weight':100,'preference':{'matchExpressions':[
            {'key':'kubernetes.io/hostname','operator':'In','values':['k3s-vm-pve']}]}}]}}
    values['worker']['affinity']=healthy_affinity
    # Jobs have immutable pod templates. A bundle-specific name lets Helm
    # create the corrected job and retire the prior evaluation cleanly.
    patch = [{"op": "add", "path": "/spec/suspend", "value": not bool(replicas)}, {"op": "replace", "path": "/metadata/name", "value": "household-video-daft-job-" + pin}]
    patch.append({'op':'add','path':'/spec/template/spec/imagePullSecrets','value':[{'name':'ghcr-credentials'}]})
    patch += [{"op": "add", "path": "/spec/template/spec/volumes/-", "value": value} for value in volumes]
    resources = [
        {"apiVersion": "source.toolkit.fluxcd.io/v1", "kind": "OCIRepository",
         "metadata": {"name": "daft-quickstart", "namespace": "claudecodeui"},
         "spec": {"interval": "24h", "url": "oci://ghcr.io/eventual-inc/daft/quickstart",
                  "ref": {"digest": "sha256:746dc596b94d91d19614c1671c41e164f0ca57a569b3674be34ce6a528ec7c11"}}},
        {"apiVersion": "helm.toolkit.fluxcd.io/v2", "kind": "HelmRelease",
         "metadata": {"name": "household-video-daft", "namespace": "claudecodeui"},
         "spec": {"interval": "10m", "timeout": "15m",
                  "chartRef": {"kind": "OCIRepository", "name": "daft-quickstart"},
                  "install": {"disableWaitForJobs": True},
                  "upgrade": {"disableWaitForJobs": True, "force": False},
                  "values": values, "postRenderers": [{"kustomize": {"patches": [{
                      "target": {"kind": "Job", "name": "household-video-daft-job"},
                      "patch": yaml.safe_dump(patch, sort_keys=False)}, {
                      'target':{'kind':'Deployment'},'patch':yaml.safe_dump([
                          {'op':'add','path':'/spec/template/spec/imagePullSecrets','value':[{'name':'ghcr-credentials'}]}
                      ],sort_keys=False)}, {
                      'target':{'kind':'Deployment','name':'household-video-daft-worker'},
                      'patch':yaml.safe_dump([{'op':'replace','path':'/spec/strategy','value':{
                          'type':'RollingUpdate','rollingUpdate':{'maxSurge':0,'maxUnavailable':1}}}],sort_keys=False)}, {
                      'target':{'kind':'Deployment','name':'household-video-daft-head'},
                      'patch':yaml.safe_dump([{'op':'add','path':'/spec/replicas','value':replicas}, {'op':'replace','path':'/spec/template/spec/containers/0/args/0',
                          'value':'ulimit -n 65536; exec ray start --head --block --disable-usage-stats --include-dashboard=false --dashboard-agent-listen-port=52365 --memory=2147483648 --object-store-memory=268435456 --metrics-export-port=8080 --num-cpus=0'}],sort_keys=False)}, {
                      'target':{'kind':'Deployment'},'patch':yaml.safe_dump([
                          {'op':'replace','path':'/spec/template/spec/containers/0/readinessProbe/periodSeconds','value':10},
                          {'op':'replace','path':'/spec/template/spec/containers/0/livenessProbe/periodSeconds','value':30},
                          {'op':'replace','path':'/spec/template/spec/containers/0/livenessProbe/failureThreshold','value':5}
                      ],sort_keys=False)}]}}]}},
        {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy",
         "metadata": {"name": "household-video-daft", "namespace": "claudecodeui"},
         "spec": {"podSelector": {"matchLabels": {"app.kubernetes.io/instance": "household-video-daft"}},
                  "policyTypes": ["Ingress"], "ingress": [
                      {"from": [{"podSelector": {"matchLabels": {"app.kubernetes.io/instance": "household-video-daft"}}}]},
                      {"from": [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "monitoring"}}}], "ports": [{"port": 8080, "protocol": "TCP"}]}]}},
    ]
    # The upstream chart has one homogeneous worker pool. Add a standard Ray
    # worker Deployment for the distinct NVIDIA resource; Kubernetes selects
    # its node. CPU work has no GPU request and remains eligible for CPU workers.
    labels = {"app.kubernetes.io/instance": "household-video-daft", "app.kubernetes.io/component": "gpu-worker"}
    gpu_image = images['cuda']
    gpu_env=[{**entry,'value':'host.name=$(NODE_NAME),workload.backend=$(NODE_NAME)/cuda'}
             if entry['name']=='OTEL_RESOURCE_ATTRIBUTES' else entry for entry in env]
    resources.append({"apiVersion": "apps/v1", "kind": "Deployment",
        "metadata": {"name": "household-video-daft-gpu-worker", "namespace": "claudecodeui", "labels": labels},
        "spec": {"replicas": replicas, "strategy": {"type": "Recreate"}, "selector": {"matchLabels": labels},
                 "template": {"metadata": {"labels": labels,'annotations':{'household-video/head-node':values['head']['nodeSelector']['kubernetes.io/hostname']}}, "spec": {
                     'imagePullSecrets':[{'name':'ghcr-credentials'}],
                     "runtimeClassName": "nvidia", "automountServiceAccountToken": False,
                     "initContainers": [{"name": "wait-for-head", "image": values["image"],
                         "command": ["/bin/bash", "-ec", "until ray health-check --address household-video-daft-head.claudecodeui.svc.cluster.local:6379; do sleep 2; done"],
                         "resources": {"requests": {"cpu": "100m", "memory": "256Mi"}, "limits": {"memory": "512Mi"}}}],
                     "containers": [{"name": "ray-worker", "image": gpu_image,
                         "command": ["/bin/bash", "-ec", "exec ray start --block --disable-usage-stats --address=household-video-daft-head.claudecodeui.svc.cluster.local:6379 --num-cpus=1 --num-gpus=1 --memory=2147483648 --object-store-memory=268435456 --metrics-export-port=8080"],
                         "env": gpu_env + [{"name": "RAY_ADDRESS", "value": "household-video-daft-head.claudecodeui.svc.cluster.local:6379"},
                                       {"name": "NVIDIA_DRIVER_CAPABILITIES", "value": "compute,utility,video"}],
                         "resources": {"requests": {"cpu": "500m", "memory": "2Gi", "nvidia.com/gpu": 1},
                                       "limits": {"memory": "4Gi", "nvidia.com/gpu": 1}},
                         "volumeMounts": [{"name": "shm", "mountPath": "/dev/shm"},
                                          {'name':'originals','mountPath':'/external/gphotos','readOnly':True}],
                         "readinessProbe": {"exec": {"command": ["ray", "health-check"]}, "periodSeconds": 10, "timeoutSeconds": 5}}],
                     "volumes": [{"name": "shm", "emptyDir": {"medium": "Memory", "sizeLimit": "256Mi"}},
                                 {'name':'originals','hostPath':{'path':'/mnt/gphotos/library','type':'Directory'}}]}}}})
    # A Deployment restarts the server-side driver indefinitely. Durable
    # custody/PG identities resume work after crashes without changing claims.
    driver_labels={'app.kubernetes.io/instance':'household-video-daft','app.kubernetes.io/component':'video-driver'}
    resources.append({'apiVersion':'apps/v1','kind':'Deployment',
        'metadata':{'name':'household-video-daft-video-driver','namespace':'claudecodeui'},
        'spec':{'replicas':replicas,'strategy':{'type':'RollingUpdate','rollingUpdate':{'maxSurge':1,'maxUnavailable':0}},'selector':{'matchLabels':driver_labels},
            'template':{'metadata':{'labels':driver_labels,'annotations':{'household-video/head-node':values['head']['nodeSelector']['kubernetes.io/hostname']}},'spec':{
                'affinity':healthy_affinity,
                'automountServiceAccountToken':False,'imagePullSecrets':[{'name':'ghcr-credentials'}],
                'containers':[{'name':'driver','image':images['cpu'],
                    'command':['/bin/bash','/bundle/kubernetes_bootstrap.sh'],'env':driver_env,
                    'resources':{'requests':{'cpu':'200m','memory':'512Mi'},'limits':{'memory':'4Gi'}},
                    'volumeMounts':[{'name':name,'mountPath':'/'+name,'readOnly':True} for name in ('bundle','credentials','hostkeys')]}],
                'volumes':volumes}}}})
    bootstrap=(HERE/'bootstrap_pg.sh').read_bytes()
    shutil.copyfile(HERE/'bootstrap_pg.sh',DEST/'bootstrap_pg.sh')
    pg_pin=hashlib.sha256(bootstrap+(DEST/'pg-database.sops.yaml').read_bytes()+
                         (DEST/'pg-claudecodeui.sops.yaml').read_bytes()).hexdigest()[:12]
    pg_bundle='household-video-daft-pg-'+pg_pin
    resources.append({'apiVersion':'batch/v1','kind':'Job',
        'metadata':{'name':pg_bundle,'namespace':'database'},
        'spec':{'backoffLimit':6,'template':{'spec':{'restartPolicy':'OnFailure','automountServiceAccountToken':False,
            'nodeSelector':{'kubernetes.io/hostname':'k3s-vm-pumped-piglet-gpu'},
            'containers':[{'name':'bootstrap','image':'docker.io/timescale/timescaledb-ha@sha256:6a6dad769b4a37e251648eecfd3c7b3b762d130f987402e09604e6e3107617a1',
                'command':['/bin/bash','/bundle/bootstrap_pg.sh'],
                'env':[{'name':'PGHOST','value':'postgres-postgresql.database.svc.cluster.local'},
                       {'name':'PGDATABASE','value':'photo_enrichment'},{'name':'PGUSER','value':'postgres'},
                       {'name':'PGPASSWORD','valueFrom':{'secretKeyRef':{'name':'postgres-credentials','key':'postgres-password'}}},
                       {'name':'DAFT_PASSWORD','valueFrom':{'secretKeyRef':{'name':'household-video-daft-pg','key':'password'}}}],
                'resources':{'requests':{'cpu':'10m','memory':'64Mi'},'limits':{'cpu':'250m','memory':'256Mi'}},
                'volumeMounts':[{'name':'bundle','mountPath':'/bundle','readOnly':True}]}],
            'volumes':[{'name':'bundle','configMap':{'name':pg_bundle}}]}}}})
    (DEST / "resources.yaml").write_text(yaml.safe_dump_all(resources, sort_keys=False))
    (DEST / "kustomization.yaml").write_text(yaml.safe_dump({
        "apiVersion": "kustomize.config.k8s.io/v1beta1", "kind": "Kustomization",
        "resources": ["resources.yaml",'pg-database.sops.yaml','pg-claudecodeui.sops.yaml'], "configMapGenerator": [{"name": bundle,
        "namespace": "claudecodeui", "files": files, "options": {"disableNameSuffixHash": True}},
        {'name':pg_bundle,'namespace':'database','files':['bootstrap_pg.sh'],'options':{'disableNameSuffixHash':True}}]}, sort_keys=False))
    private = HERE / "private"
    (private / "kubernetes-values.yaml").write_text(yaml.safe_dump(values, sort_keys=False))
    print(DEST)


if __name__ == "__main__":
    main()
