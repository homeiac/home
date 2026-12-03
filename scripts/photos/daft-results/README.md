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
The CPU worker and NVIDIA worker provide the qualification topology; they are
not a production scaling policy or a limit on the remaining video set. Neither
the job nor worker pools assign individual videos to machines. Kubernetes places
pods using their requests, and Daft/Ray schedules operations by declared resources.

The GPU operation uses Daft's documented `@daft.cls(gpus=1)` API and CuPy to run
an integer image reduction on retained frame bytes, checking the exact answer
against the CPU. Its receipt records the physical GPU name and actual executor.
The GPU image includes CUDA 12.1.1; compute, utility and video driver capabilities
are enabled. This does not itself prove NVDEC/NVENC or accelerated video scaling;
those require a real-video codec/geometry qualification before adoption.
GPU qualification is a separate Kubernetes Job. The CPU job does not import
CuPy, request a GPU, or wait for GPU/DRM qualification to finish.

The GPU Operator selects a new eight-slot sharing profile for existing consumers
and Daft. The original four-slot ConfigMap is retained for rollback.
These slots share one RTX3070 and provide no separate VRAM reservation. The new
ConfigMap reference lets the operator apply the profile without relying on an
in-place ConfigMap update being watched. Existing workload allocations are kept.
At preparation, live GPU usage was 417 MiB of 8192 MiB with 0–1% compute utilization.
Kubernetes reported 995m unreserved Piglet CPU, so the new GPU worker requests 500m
and may burst; no CPU limit or existing reservation is changed.

Still Fawn's AMD driver was repaired separately through GitOps (PR387).
Real VAAPI decode, scale and encode passed. Daft's current video decoder uses
the NVIDIA worker; an AMD Daft worker is not yet selected.

## Ownership and storage

The job, head and workers run in Kubernetes without a Mac driver. The job mounts
the existing Proxmox SSH key and pinned known-hosts ConfigMap. Neither workers
nor the Ray head receive those credentials. The job reads retained images through
the established authenticated Piglet-host route and sends verified bytes through
Ray; Piglet host paths are not assumed to exist in a Kubernetes VM.

Canonical video state and the existing indexer remain on Piglet. Derived results
are stored separately. The chart's one-hour deadline is disabled. Kubernetes
restarts failed driver containers; deployment controllers own the head/workers.
Actual disconnect/restart recovery and workload throughput require runtime
qualification. The worker images install `daft[postgres,audio,video]==0.7.26`,
PyAV17 and FFmpeg at build time. CUDA also includes CuPy. Runtime startup does
not install packages. Build smoke imports discard only BuildKit's injected
OTel socket variables; runtime pods receive the existing collector endpoint.

## GPU video frames and PostgreSQL

`video_job.py` is a Kubernetes Deployment with automatic restart, independent
of the Mac. It reads canonical pending/running enrollments without changing
their claims. Sources with accepted pieces are left for the native continuation;
completed videos and their model work are not repeated. The actual current
intake, rather than an old 51-video cutoff, determines extraction work.

The GPU actor requests `gpus=1`. It opens the read-only original library on the
NVIDIA node, verifies the full source hash, and requires PyAV hardware decoding
with software fallback disabled. Codec keyframes come from demux packet flags
and PTS, because NVDEC's decoded-frame keyframe flags were not reliable in the
real HEVC qualification. It retains keyframes plus 8Hz samples with rational
timestamps and the qualified display geometry, writing JPEGs to Piglet custody.
Provisional receipts allow a metadata retry without repeating successful decode.

Daft's official PostgreSQL catalog reads the native `household_video_index`
views, with extensions disabled and read-only transactions. Its separate output
table is `household_video_daft.frames`: exact source version, profile, PTS,
frame path/hash, keyframe flag, executor and GPU proof. Appends are transactional,
receipt/PTS keys prevent duplicate retries, and connector readback must match
every row. Piglet revalidates fresh source authority and hashes each frame before
publication. No native outbox acknowledgments, claims, model observations or
native completion counts are written by this supplemental pipeline.

The driver uses a dedicated `household_video_daft` role. Its credential is
SOPS-encrypted in Git. A database-namespace bootstrap Job uses the existing
admin Secret to grant SELECT on the native views and ownership of only the
isolated Daft schema. Host credentials are not transferred to workers or pods.

Still's kubelet became unreachable and its node reported Ready=Unknown during
rollout. Workload affinity temporarily excludes that node and prefers PVE for
the driver/CPU worker; GPU tasks still require Piglet's NVIDIA resource. Measured
PVE reservations had 1.235 CPU and 1.714GiB free. The CPU worker reserves one CPU
and 1GiB, the I/O driver 200m and 512MiB, with no CPU limits. Driver updates permit
a replacement pod while an unreachable predecessor terminates; exact receipt
replay and the PG primary key protect publication. Requalify Still's network and
Ray membership before removing this workload-scoped exclusion.

The Ray head runs on Piglet's larger VM, reserving 500m CPU and 2GiB. PVE's
4GiB VM had only 375MiB available, sustained memory/IO pressure, and health CLI
timeouts; the Ray dashboard alone started ten module processes. Disable that
unused dashboard and use existing Grafana/OTel. Readiness probes keep the same
Ray health check at a lower frequency. Head-placement annotations reconnect
this workload's GPU worker and driver when the head moves.

CPU worker rollouts permit one unavailable replica and no surge: a one-worker
pool otherwise needs a second full CPU reservation before releasing the old
worker. `unblock_rollout.py` is a server-owned recovery operator for an already
selected head move. It requires zero PG output and no started Daft GPU worker
containers before draining only the obsolete Daft Helm deployments. Its receipt
records the selected topology and each compare-and-swap scale operation.

`verify_video_output.py` independently reads PG through the existing host route,
checks every stored frame and receipt hash, and retains a verification receipt
on Piglet. `inspect_video_inputs.py` reads the live eligible cohort.

## Retained phone video geometry

The existing decoder rejected phone streams with unspecified sample aspect ratio.
`server-migration/display_geometry.py` records that uncertainty explicitly and
uses the encoded pixel grid. It accounts for container cropping, chroma-aligned
crop rounding, rotation, and rebased display translation when mapping landmarks
back to the original stream. Invalid ratios, reflection and shear still fail.
`qualify_real_geometry.py` compared nine retained source videos with FFmpeg's
automatic display transform: dimensions and decoded pixels matched exactly.
The immutable worker qualification also passed its six decoder checks.

`select_geometry.py BACKEND ASSET` selects a qualified decoder and recovers only
that asset's exact, positively reaped geometry failure through the native owner.
It waits for fresh native source metadata before briefly stopping the metadata
controller to change its locked binding. Remote models and the independent
indexer keep running. Source changes and unconfirmed cleanup fail closed.
The server-owned updater completed selection on Piglet; source completion remains
a separate acceptance check. `check_asset.py ASSET` reads canonical state, hashes
stored frames when present, and checks the actual exposed index revision.
This repair is not evidence that Daft has completed any remaining video.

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
