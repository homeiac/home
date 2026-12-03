"""Generate Flux IaC around the verified, unmodified official Daft chart."""
from pathlib import Path
import hashlib
import shutil

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DEST = ROOT / "gitops/clusters/homelab/apps/photo-enrichment/daft"


def main() -> None:
    """Produce reviewable chart configuration and its source-bound job bundle."""
    DEST.mkdir(exist_ok=True)
    files = ["kubernetes_job.py", "kubernetes_bootstrap.sh", "enrich.py"]
    pin = hashlib.sha256(b"".join((HERE / name).read_bytes() for name in files)).hexdigest()[:12]
    bundle = "household-video-daft-" + pin
    for name in files:
        shutil.copyfile(HERE / name, DEST / name)
    env = [
        {"name": "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT", "value": "http://photo-otel.monitoring.svc.cluster.local:4318/v1/metrics"},
        {"name": "OTEL_EXPORTER_OTLP_PROTOCOL", "value": "http/protobuf"},
        {"name": "OTEL_SERVICE_NAME", "value": "household-video-daft"},
        {"name": "DO_NOT_TRACK", "value": "true"},
        {"name": "RAY_USAGE_STATS_ENABLED", "value": "0"},
        {"name": "OMP_NUM_THREADS", "value": "1"},
        {"name": "OPENBLAS_NUM_THREADS", "value": "1"},
    ]
    selector = {"kubernetes.io/hostname": "k3s-vm-pumped-piglet-gpu"}
    values = {
        "fullnameOverride": "household-video-daft", "distributed": True,
        "image": "rayproject/ray:2.59.2-py311-cpu@sha256:dea01ee40be0702ad202b8e244e2005190bbde994081cc2fdbe13e4c33425272",
        "monitoring": {"enabled": False},
        "head": {"nodeSelector": selector, "env": env,
                 "resources": {"requests": {"cpu": "250m", "memory": "1Gi"}, "limits": {"memory": "3Gi"}}},
        "worker": {"replicas": 2, "env": env,
                   "resources": {"requests": {"cpu": "1", "memory": "2Gi"}, "limits": {"memory": "4Gi"}},
                   "affinity": {
                       "nodeAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": [{"matchExpressions": [{
                           "key": "kubernetes.io/hostname", "operator": "In", "values": ["k3s-vm-pumped-piglet-gpu", "k3s-vm-still-fawn"]}]}]}},
                       "podAntiAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": [{"labelSelector": {"matchLabels": {
                           "app.kubernetes.io/instance": "household-video-daft", "app.kubernetes.io/component": "worker"}}, "topologyKey": "kubernetes.io/hostname"}]}}},
        "job": {"command": ["/bin/bash", "/bundle/kubernetes_bootstrap.sh"],
                "nodeSelector": selector, "restartPolicy": "OnFailure", "activeDeadlineSeconds": None,
                "backoffLimit": 6,
                "env": env + [{"name": "DAFT_GCS_ADDRESS", "value": "household-video-daft-head.claudecodeui.svc.cluster.local:6379"}],
                "resources": {"requests": {"cpu": "250m", "memory": "1Gi"}, "limits": {"memory": "4Gi"}},
                "volumeMounts": [{"name": name, "mountPath": "/" + name, "readOnly": True} for name in ("bundle", "credentials", "hostkeys")]},
    }
    volumes = [
        {"name": "bundle", "configMap": {"name": bundle}},
        {"name": "credentials", "secret": {"secretName": "proxmox-ssh-key", "defaultMode": 292}},
        {"name": "hostkeys", "configMap": {"name": "video-codex-hostkeys"}},
    ]
    patch = [{"op": "add", "path": "/spec/template/spec/volumes/-", "value": value} for value in volumes]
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
                  "upgrade": {"disableWaitForJobs": True, "force": True},
                  "values": values, "postRenderers": [{"kustomize": {"patches": [{
                      "target": {"kind": "Job", "name": "household-video-daft-job"},
                      "patch": yaml.safe_dump(patch, sort_keys=False)}]}}]}},
        {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy",
         "metadata": {"name": "household-video-daft", "namespace": "claudecodeui"},
         "spec": {"podSelector": {"matchLabels": {"app.kubernetes.io/instance": "household-video-daft"}},
                  "policyTypes": ["Ingress"], "ingress": [
                      {"from": [{"podSelector": {"matchLabels": {"app.kubernetes.io/instance": "household-video-daft"}}}]},
                      {"from": [{"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": "monitoring"}}}], "ports": [{"port": 8080, "protocol": "TCP"}]}]}},
    ]
    (DEST / "resources.yaml").write_text(yaml.safe_dump_all(resources, sort_keys=False))
    (DEST / "kustomization.yaml").write_text(yaml.safe_dump({
        "apiVersion": "kustomize.config.k8s.io/v1beta1", "kind": "Kustomization",
        "resources": ["resources.yaml"], "configMapGenerator": [{"name": bundle,
        "namespace": "claudecodeui", "files": files, "options": {"disableNameSuffixHash": True}}]}, sort_keys=False))
    private = HERE / "private"
    (private / "kubernetes-values.yaml").write_text(yaml.safe_dump(values, sort_keys=False))
    print(DEST)


if __name__ == "__main__":
    main()
