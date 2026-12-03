# Daft on Kubernetes

Uses Daft's official `quickstart` Helm chart in distributed mode (Ray), managed
by the existing photo-enrichment Flux Kustomization. Chart 0.1.0 and the official
Ray 2.59.2 Python 3.11 image are pinned by verified registry digests.

The running video driver extracts missing codec keyframes and interval samples
on Piglet's NVIDIA worker, retains them on Piglet, and publishes them through
Daft's PostgreSQL connector. Daft/Ray schedules the GPU class with `gpus=1`;
Kubernetes manages the driver, head and workers independently of the Mac.
The image smoke Job checks the prebuilt runtime without installing packages.

Verified on 2026-12-03: six real incomplete sources produced 483 stored frames,
including 69 codec keyframes. All 483 PostgreSQL rows matched their complete
receipts, stored file hashes, source versions, producing Ray node, immutable
CUDA image and pod UID. PyAV reported hardware decoding with software fallback
disabled. Resizing and JPEG encoding currently run on the CPU. This is useful
supplemental indexing evidence; it does not count as native inference completion
or establish temporal joint tracking.

The final recovered source contributed 366 GPU-decoded frames and 42 codec
keyframes, with its native model work independently accepted and indexed. The
AVI with a zero-duration video header also completed natively after full
generated-PTS qualification: 452 decoded frames, 114 native samples across both
intervals, and 57 final indexed frame files. Its qualified optional-worker
upgrade changes only the assembly clock reader; models, geometry, binaries,
stage contracts and the semantic processing contract remain identical.
`mac-slave/prepare_clock.py` prepares that immutable assembly;
`mac-slave/select_geometry.py --prepared /private/tmp/video-mac-clock-prepared.json`
uses the existing positive-reap and scheduler-lock handoff.

The remaining nine original claims belong to paused VM108. QEMU rejected a
non-reboot resume and explicitly requires reset. The guarded reset implementation
is committed, but no reset ran: automatic approval review requires explicit
authorization to discard frozen guest RAM. Logical etcd backups and surviving
voter checks are separate from passthrough-VM snapshots. Keep the nine claims
held until recovery produces request-bound result/cleanup proof.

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
The driver reconnects through Kubernetes restart when its Ray head epoch is lost,
and reuses source/decoder/image-compatible retained receipts after management
updates. The worker images install `daft[postgres,audio,video]==0.7.26`,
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
.venv/bin/python -m unittest -v test_video_custody test_pg_results
```

`prepare_kubernetes.py` generates the app under
`gitops/clusters/homelab/apps/photo-enrichment/daft/`; source scripts live here.
Validation renders the actual published chart with the same patches as Flux and
uses API-server dry-run only. Persistent deployment goes through Git and Flux.
`check_kubernetes_run.py` records actual deployed images and driver logs.
`check_otel_delivery.py` verifies the serving collector endpoint, transport from
the running driver, and actual Daft measurements at the collector. The stateless
collector can roll onto healthy nodes during node loss; Tempo/Loki storage
placement is separate.

`progress_metrics.py` exports real committed PG frame/keyframe counts and unique
source versions through the same OTLP endpoint. These gauges identify the actual
producer from custody receipts. Daft's built-in task counters remain separate:
they are per-query series, and their `node_id` is a plan node, so their retained
totals are activity evidence rather than a video completion rate or GPU identity.

Run `python -m unittest test_video_custody test_pg_results` in this directory to
exercise retained-frame corruption checks and the real PostgreSQL connector,
including replay and the dedicated role's native-view access restrictions.
The PG test requires PostgreSQL 16 binaries (`POSTGRES_BIN` can override their
directory) and starts a disposable local instance. Run `verify_video_output.py`
for independent production PG/file/image verification. It retains its receipt
under `/var/lib/household-video-daft/verification/` on Piglet.

Official references:

- [Kubernetes deployment](https://docs.daft.ai/en/stable/distributed/kubernetes/)
- [Chart source](https://github.com/Eventual-Inc/Daft/tree/main/k8s/charts/quickstart)
- [Video APIs](https://docs.daft.ai/en/stable/modalities/videos/)
- [Batch inference](https://docs.daft.ai/en/stable/use-case/batch-inference/)
- [Telemetry](https://docs.daft.ai/en/stable/observability/telemetry/)
