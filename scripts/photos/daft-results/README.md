# Daft on Kubernetes

Uses Daft's official `quickstart` Helm chart in distributed mode (Ray), managed
by the existing photo-enrichment Flux Kustomization. Chart 0.1.0 and the official
Ray 2.59.2 Python 3.11 image are pinned by verified registry digests.

The first job qualifies Kubernetes execution against previously verified real
household frames. It checks the saved input/output and JPEG SHA256 values, reuses
all saved body observations, runs Daft image measurements, and compares the exact
results with the prior server run. It returns Parquet and a read-back-verified
receipt to Piglet under `/var/lib/household-video-daft/kubernetes/`. Executor pod
names and Ray node IDs establish where computation actually happened.

This qualification job makes no model calls or canonical claim/index writes.
It does not establish remaining-video completion or temporal joint tracking.
Two worker replicas provide the two-node qualification topology; they are not
a production scaling policy or a limit on the remaining video set.

## Ownership and storage

The job, head and workers run in Kubernetes without a Mac driver. The job mounts
the existing Proxmox SSH key and pinned known-hosts ConfigMap. Neither workers
nor the Ray head receive those credentials. The job reads retained images through
the established authenticated Piglet-host route and sends verified bytes through
Ray; Piglet host paths are not assumed to exist in a Kubernetes VM.

Canonical video state and the existing indexer remain on Piglet. Derived results
are stored separately. The chart's one-hour deadline is disabled. Kubernetes
restarts failed driver containers; deployment controllers own the head/workers.
Actual disconnect/restart recovery and workload throughput still require runtime
qualification. Package installation currently occurs at job/runtime-env startup;
the captured Linux lock documents the previously installed full Daft environment.

Existing `photo-otel` receives OTLP/HTTP metrics. No duplicate Prometheus or Grafana
sidecars are deployed. The Ray service remains ClusterIP; a NetworkPolicy limits
incoming Ray traffic to this workload, with monitoring allowed on its metrics port.

## Reproduce and validate

```sh
mise exec python@3.11.15 -- bash bootstrap.sh
.venv/bin/python -m pip install PyYAML==6.0.4
bash inspect_chart.sh
python3 inspect_image.py
.venv/bin/python prepare_kubernetes.py
.venv/bin/python validate_kubernetes.py --server
.venv/bin/python -m unittest -v test_enrich.py
```

`prepare_kubernetes.py` generates the app under
`gitops/clusters/homelab/apps/photo-enrichment/daft/`; source scripts live here.
Validation renders the actual published chart with the same patches as Flux and
uses API-server dry-run only. Persistent deployment goes through Git and Flux.
`check_kubernetes.py` and `check_otel.py` retain private read-only status receipts.

Official references:

- [Kubernetes deployment](https://docs.daft.ai/en/stable/distributed/kubernetes/)
- [Chart source](https://github.com/Eventual-Inc/Daft/tree/main/k8s/charts/quickstart)
- [Video APIs](https://docs.daft.ai/en/stable/modalities/videos/)
- [Batch inference](https://docs.daft.ai/en/stable/use-case/batch-inference/)
- [Telemetry](https://docs.daft.ai/en/stable/observability/telemetry/)
