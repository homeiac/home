# Cricket discovery G1-F5: hardware, readiness and integration

Date: 2026-11-28 (America/Los_Angeles). Issue: [#250](https://github.com/homeiac/home/issues/250).
Status: discovery only; no hardware route selected or admitted. This is a later
user-requested addition to the [G1 outcome registration](cricket-discovery-g1-20261128.md),
after its initial `6903ad5d` revision. It includes integration/ownership effort,
not just a list of devices. Owners I/M/K/G have the meanings registered there.

## Evidence and scope

Started from `proxmox/inventory.txt` and `scripts/perf/cricket-compute-policy.json`
at `90c59ffa7bd051d3af4d24cc52fc57e725eccdcf`. Fresh read-only captures span
**10:48:10–10:51:34 PST**, plus the separately timestamped owner receipt. Used the
existing `inspect-compute-readiness.py` and `observe-shared-workloads.py`; private
metadata collectors read sysfs/proc, VM configuration, ZFS pool metadata, Kubernetes
allocations and selected Frigate configuration/stats. K3s guest reads used
`qm guest exec` through the inventoried Proxmox hosts. No `/dev` device was opened,
claimed, initialized, reset or benchmarked. No packages/models were installed,
frames decoded, feeds added, inference launched or runtime settings changed.

The user subsequently verified physical attachment of Coral to **piglet USB**,
relayed by G in this checkpoint. That corroborates the host/VM105 enumeration
below and supersedes the old still-fawn location. It confirms location only.
Configured passthrough, active use, service ownership and free capacity remain
different facts. Do not test a passed-through Coral from its Proxmox host.

Private receipt root:
`~/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-28/g1-hardware/`.
`manifest.json` hashes 23 metadata/script files; its SHA-256 is
`be944a0d4de6871bcb96e3b1e6c4609d4de79775117f1d19995d700de328a313`.
Receipts include `*-devices.json`, host/guest readiness JSON, `cluster.json`,
`local-mac.json`, `peers.json`, `frigate-effective.json`,
`ki-owner-reservations.json` and collection notes. They contain private infrastructure
details and are not committed. A failed fun-bedbug readiness collector was retried
once and failed again; the metadata fallback successfully read CPU/memory/disk/VM
facts, but did not establish the missing CPU/pressure sample. No failed inspection
is counted as a passed readiness test.

## Physical pools and current assignment

Memory values are snapshot OS-reported total/available GiB, not allocations offered
to cricket. Host memory includes guests; guest available memory must not be added
to host available memory. CPU counts below are logical CPUs. Listed, present,
assigned, occupied, offline and usable are deliberately separate statuses.

| Physical pool | Listed versus fresh presence/assignment | CPU / memory and storage locality | Current demand / usable status |
| --- | --- | --- | --- |
| Local Mac M5 Pro | Present: 18 CPU cores, 20-core Apple GPU, Metal 4 reported; one machine with shared 48 GiB memory. Metal slots are not separate GPUs. Other Apple accelerators were not independently inventoried. | CPU/Metal share memory and I/O; private fixture bytes local. Remote original fetch/transfer and selected decode runtime remain unqualified. | K's current receipt confirms photo 4 Metal contexts reserved; 3 processing/1 momentarily idle. Protect pet and scheduled media-summary demand. Existing serving route usable for incumbent work; new model/stage and VideoToolbox path unverified. |
| pumped-piglet | Present Xeon W-2135, 12 CPUs; one NVIDIA `10de:2484` RTX 3070, host driver `vfio-pci`, assigned VM105, guest `nvidia`. USB `1a6e:089a` enumerates on host and VM105; user confirms Coral physically here. | Host 62.39/3.20 GiB; VM105 10 vCPU, 32 GiB configured (OS 31.32/12.02 GiB). Original media ZFS `gphotos` is exposed to VM105 by virtiofs at `/mnt/gphotos`; source access/copy cost still needs selected-worker verification. NVMe `local-2TB-zfs` and `local-3TB-backup` ONLINE. | Photo 3 RTX workers, Frigate, Immich ML/server and Ollama share this physical device/host. K3s advertises four GPU allocation units; repository time-slicing config has four replicas, not four GPUs. Four running consumer pods each request one unit. No spare allocation inferred. Coral active owner/runtime unverified. |
| still-fawn | Present i5-4460, 4 CPUs; Intel iGPU host `i915`; AMD `1002:67df` host `vfio-pci` assigned VM108. Guest sees AMD PCI device but no bound driver or render node. Both Coral USB IDs remain in VM108 config, but no matching device enumerates on host/guest. Old listed physical Coral location is stale. | Host 31.19/1.24 GiB; VM108 4 vCPU, 25 GiB configured (OS 24.45/19.71 GiB). 700 GiB guest disk. Host `rpool` reports **DEGRADED**, superseding old ONLINE note. VM config lists Crucible virtiofs but guest capture did not show it mounted. | Existing K3s services own guest resources. AMD VAAPI is listed intent, not a functioning guest decode path. No current still-fawn pod device mount established TPU use; that alone would not exclude guest processes. Storage readiness requires separate owner review, no repair authorized. |
| pve | Present Intel N100, 4 CPUs, Intel `8086:46d1` with `i915`/render node. VM107 is running and K3s Ready, contrary to old standby/powered-off inventory note. | 15.37/1.54 GiB host; VM107 2 vCPU/4 GiB configured, 50 GiB disk. `rpool` ONLINE; original media not shown local. | OPNsense, MAAS, Docker/cloudflared and K3s guests share host. Intel decode/model runtime and source transfer unverified. Running guests are reservations, not additive physical capacity. |
| chief-horse | Present i3-4010U, 4 CPUs, Intel `8086:0a16`/`i915` render node. HAOS VM116 running; VM109 stopped. | 7.66/0.94 GiB host; HAOS configured 4 vCPU/6 GiB. `local-256-gb-zfs` ONLINE. No local cricket media established. | Home Assistant service protected; no cricket runtime/source/decode qualification. Low instantaneous CPU use does not admit additional work. |
| fun-bedbug | Present AMD A9-9400, 2 CPUs, AMD `1002:98e4`/`amdgpu` render node. VM114 running, K3s Ready, contrary to old thermally disabled inventory note. | 7.22/2.19 GiB host; VM114 1 vCPU/4 GiB configured. Root ext4 about 116.32 GiB total/43.26 GiB free; no ZFS pool. | Docker LXC112 and K3s VM114 running. Thermal suitability, sustained headroom, runtime and original transfer unverified; no benchmark admitted. |
| rapid-civet | Listed physical host, intentionally offline under current instructions; not contacted or powered on. | CPU/device/memory/storage facts unverified in this capture. | Owned deferral H6 below; absence is not hardware exclusion for all future stages. |

The two VM configs (105 and 108) both contain `1a6e:089a` and `18d1:9302`
passthrough rules. These are two configurations, not evidence of two Corals.
Only one matching USB device was observed, on pumped-piglet and in its guest.
Google's [Coral USB runtime source](https://github.com/google-coral/libedgetpu/blob/master/driver/usb/usb_driver.cc)
defines `1a6e:089a` as DFU mode and `18d1:9302` as application mode. Enumeration
in DFU mode does not prove firmware health, runtime readiness or lack of an owner.
No rebind/reset or stale-configuration cleanup is part of this task.
Any later lease must fence the mapped physical device, not a USB product ID that
can change during initialization. Resolve guest processes, container permissions
and potential startup/re-enumeration conflicts between configured consumers before
admission; Frigate's USB mount remains relevant even with its CPU detector.

The same deduplication applies to AMD passthrough, CUDA contexts, container GPU
requests and VM vCPUs. Allocation metadata is not utilization, and this brief
capture cannot demonstrate a speedup or shared allowance. The pumped-piglet host's
one-second CPU reading was 100%, with VM105 at 82.37% and appreciable CPU pressure;
the unmatched snapshots are diagnostic facts, not a causal bottleneck finding.
No demand was moved in response.

## Current owners, service use and reservations

K's receipt `1795891849793929000` confirms the photo LaunchAgent running
**4 Mac Metal / 3 RTX**, 7 jobs in flight, 72,461 complete and 4,348 pending,
with zero CPU claims. Root/photo Flux Ready at `90c59ffa`. The two historical CPU
leases have empty holders and expired one-second durations. This releases no new
allowance to cricket. I has discovery ownership only; no current pool actuation
lease or capacity trial was granted. K remains integration reviewer, not a competing
CPU trial owner. Preserve 4/3/0 until coordinated measured admission.

Fresh peer receipt `1795891720` shows cricket 0 active/4 desired Mac workers and
0 queued jobs; pet 0 active; media-summary 4 offered/0 in flight. Scheduled demand
remains reserved. K retains historical Whisper 500m CPU and pet 250m requests;
these are deployment requests, not spare cores. Its later handoff confirms their
deployments 1/1 and Waffles burst/media/worker deployments 0 desired. The primary
Knowledge Index metric was stale by 278 seconds in our peer snapshot, while face
checkpoint metrics were fresh. Use the separate current owner receipt rather than
interpreting exporter staleness as an idle service.

Filtered effective Frigate config/stats receipt `1795891894138788000` confirms:

- Running on VM105, image `ghcr.io/blakeblackshear/frigate:0.16.0`.
- Detector `cpu`, four threads; **not the older documented ONNX/Coral detector**.
- `face_recognition.enabled=true`, FFmpeg `preset-nvidia-h264`, GPU request 1.
- Detector snapshot 64.59 ms; the earlier Prometheus rolling mean was 956.82 ms.
  These are different observations, neither a p95 nor a causal comparison.
- The running pod mounts `/dev/bus/usb` and `/dev/dri`; this gives potential access,
  not proof of TPU consumption. NVIDIA decode is separate demand from detection;
  enabled face recognition alone does not prove GPU utilization.

K/G acknowledged the location/config discrepancies. Coral's active consumer and
device-level owner remain unresolved. Frigate's existing service/recording owner
must participate if a proposed route changes its inputs, detector, device access
or availability. Do not treat a generic process name or unused-looking slot as
ownership handoff. No service was stopped or restarted for discovery.

## Stage/runtime compatibility research

These are credible capabilities to investigate for an observed subproblem, not a
model ranking. Literature is separate from installed runtime, source-specific
quality, useful throughput and admission. Researcher supplied this map; I owns
readiness gaps. General LLM/VLM availability does not select the route.

| Subproblem / candidate split | Established primary-source support | Local evidence and trigger |
| --- | --- | --- |
| Fetch, manifest validation, reconciliation, persistence/query | Existing repository CPU/storage paths; query O08 reads stored data, no model required | Prefer reuse of compatible originals/results. CPU 0 means no added CPU production lanes, not zero CPU use by serving, decode, tracking or databases. Verify access, transfer and bounded writer/query costs for the chosen consumer. |
| Decode/resize, then separate inference | [FFmpeg](https://ffmpeg.org/ffmpeg.html) exposes software/hardware paths; [NVIDIA NVDEC](https://docs.nvidia.com/video-technologies/video-codec-sdk/13.0/nvdec-video-decoder-api-prog-guide/index.html) is distinct from compute; [Apple VideoToolbox](https://developer.apple.com/documentation/videotoolbox) is distinct from Metal ML | Potential CPU, NVIDIA, Intel/AMD VAAPI or Apple path depends on codec, build, driver, ownership and copies. VM108 currently lacks observed guest driver/render readiness. Revisit only if D1/D2 need new frames; preserve exact time/geometry and count transfer/resize overhead. |
| Person localization on Coral, CPU alternative | Official [Coral detector models](https://coral.ai/models/object-detection/) include compiled COCO SSD MobileNet and SSDLite MobileDet plus CPU artifacts | Demonstration models, not proven distant-child/helmet cricket recall. Revisit if subject localization is a measured gap; pin model/preprocessing/class mapping and evaluate ordinary/missed cases. No model downloaded here. |
| Single-subject pose on Coral + host preparation | Official [PyCoral MoveNet example](https://github.com/google-coral/pycoral/blob/master/examples/movenet_pose_estimation.py) uses a compiled single-pose Lightning artifact and 17 keypoints | Selected-subject/crop semantics needed with multiple people; poses do not name Adil. Repository is archived, so dependency readiness is explicit. Revisit if motion evidence is needed and ownership/runtime are resolved. |
| Multi-person pose on Coral + CPU decoding | Official [Coral PoseNet](https://github.com/google-coral/project-posenet) uses TPU feature extraction with a CPU custom pose-decoder operation | Archived custom-op/runtime dependencies and CPU cost remain open. Output is anonymous pose evidence, not a delivery outcome. No arbitrary pose graph is assumed to compile. |
| Temporal association after detections | [ByteTrack reference](https://github.com/ifzhang/ByteTrack/blob/main/yolox/tracker/byte_tracker.py) performs host-side prediction/matching over detections | Detector may run on another device; tracker is not automatically a TPU graph. Add only for measured association errors; cuts/pans/crossings, actor uncertainty and stable event correction lineage remain required. |
| Temporal localization and residual reasoning | R1's purpose-built candidates and [PyTorch MPS](https://docs.pytorch.org/docs/stable/notes/mps.html) illustrate separate model/runtime choices | No Coral-compatible artifact established here for CricTAL, PoseC3D, ActionFormer or arbitrary VLMs. CUDA/Metal/CPU fit and useful quality need the selected graph/profile; existing serving contexts do not qualify a different model. |

Coral's [model requirements](https://coral.ai/docs/edgetpu/models-intro/) require
compatible quantized TFLite, supported operations, static tensor sizes and a
compiled artifact. Unsupported operations can leave remaining execution on CPU;
successful compilation does not establish full offload or useful speed. Preserve
mapping reports and measure the host/device path only in a later authorized trial.
The [compiler environment](https://coral.ai/docs/edgetpu/compiler/) is distinct from
the inference environment; checking documentation does not require opening the TPU.
No compiler/runtime compatibility or firmware-health test has been run here.

## Integration alternatives, effort and concrete approval boundaries

Frigate's [detector contract](https://docs.frigate.video/configuration/object_detectors/)
is object detection with configured runtime/model interfaces. A compatible detector
does not supply cricket pose, named actor, temporal phases or bowler credit.
Its [restream](https://docs.frigate.video/configuration/restream/) can reuse a camera
connection, but adds a consumer path with its own workload. These current upstream
interfaces require version checks against deployed 0.16.0 before any integration.

| Alternative to assess | Required integration work and same-source evidence | Contention/service impact, rollback and approval |
| --- | --- | --- |
| Reuse cricket/Immich stored evidence and original playback | Existing source/version/owner IDs and time mapping; fill D1 labels before new processing. Frigate event reuse only if an exact original/source-time crosswalk exists; no such overlap has been established for this cricket album. | Lowest new service coupling; preserves current originals/annotations. Read-only discovery already authorized. Any later query/persistence adapter still follows G2 and publication gates. |
| Consume an existing Frigate feed or retained events | First prove it depicts the requested source and preserve native/source/time/retention/access provenance. Restream transport is not analytical output; object boxes/labels do not replace pose or temporal evidence. Assess API/version, bounded consumer load, retention and cold/failure behavior. | Reading a new continuous feed may add decode/network demand even without changing camera settings. Need concrete feed scope, owner coordination and approved budget before sustained use. Stop the added consumer to roll back; preserve surveillance/recording and verify recovery. No feed requested or consumed here. |
| Supply album media as a new Frigate input | Upstream documents a [direct file dummy-camera input](https://docs.frigate.video/troubleshooting/dummy-camera/); verify deployed-version support before inventing a stream adapter. Either route needs source-relative clock mapping, per-source isolation, detector output adapter and canonical evidence links. An archived video is not an existing security camera source. Compare that effort with a bounded independent offline worker. | Adding input/model/config can increase surveillance latency or require rollout. Needs separate approved proposal, backup, GitOps change and removal/restore/readback plan. No authorization to add a camera/feed follows from discovery. |
| Separate worker in the verified owning guest/container | Resolve Coral consumer ownership and exact runtime/model readiness; preserve native evidence formats. Host preprocessing, transfers and postprocessing remain budgeted. Device presence alone cannot grant a worker lease. | Competes with CPU/memory/USB/GPU/decode/storage users. Requires single actuator owner, reservations, quality plan and admission. Rollback drains only the added worker and verifies lease/process/device cleanup without disturbing baseline services. |
| Stop a service or reassign/reset hardware | Consider only if a selected outcome demonstrably needs it and non-disruptive reuse/coexistence is unsuitable. Identify affected cameras/recording/face/decode paths and actual current holder first. | Requires explicit approval of the concrete interruption window, lost/degraded surveillance scope, backup/config, reassignment and rollback/verification steps. Discovery grants none. Do not stop Frigate, rebind USB, restart a VM or initialize a passed-through TPU to resolve uncertainty. |

The independent challenger reviewed these alternatives and added three constraints:
actual access paths determine ownership, physical-device fencing must survive
re-enumeration, and a feed needs evidence equivalence as well as source overlap.
Restream/transcode transforms can change frame selection, geometry, timestamps and
audio synchronization; service boxes must bind to the exact rendition/transform.
Sampled service events cannot establish full-delivery coverage or valid negatives.
Preserve provenance and keep live input separate from an offline holdout. A future
service change must protect measured service SLOs and recording behavior, not just
cricket completion counters.

## Owned readiness gaps and revisit conditions

| ID / linked discovery gap | Accountable owner / unresolved evidence | Revisit condition |
| --- | --- | --- |
| H1 / D4–D5: Coral ownership | I coordinates; K/G review, actual service/device owner still to be acknowledged. User confirms physical piglet attachment, but duplicate passthrough config and active consumer/runtime remain unresolved. | Before any device opening, model compilation/execution plan or allocation; propose only an owning-guest test under separate approval. Preserve existing host test prohibition. |
| H2 / D2,D5: runtime and stage split | I; exact model artifact, package/version/custom-op support, codec/profile and preprocessing/CPU fallback unverified. | D1 demonstrates a subproblem gap and G2 selects a bounded readiness plan; quality and end-to-end cost before any winner. Hardware availability is not the trigger by itself. |
| H3 / D4–D5: storage/locality | I records; actual storage repair owner must be acknowledged separately. Still-fawn DEGRADED, guest mount/driver gaps, other host transfer paths and backup/restore readiness unresolved. | Before selecting affected storage/worker path; request dated health/ownership evidence and concrete repair proposal if necessary. No benchmark cause or repair permission inferred. |
| H4 / D5: service budgets and permissions | I proposes, incumbent owners approve boundaries; preserve K's 4/3/0 and scheduled demand. Frigate uses CPU detection plus configured NVIDIA decode; no measured shared headroom here. | Before sustained feed consumption or trials: current owners/leases, service metrics/recording behavior, protected reservations, rollback and required interruption approval. |
| H5 / D4: source/feed adapter | I with K/M review; album-to-Frigate source overlap, timestamps, access and output semantics unproven. | Only if reuse provides sufficient evidence for D1 with less integration work; reject same-file/time-proximity identity shortcuts. Missing overlap favors existing original/evidence path without declaring a hardware winner. |
| H6 / D5,D7: offline/other accelerators | I; rapid-civet offline, other accelerator presence/runtime not independently established; Intel/AMD/Apple paths unqualified for selected cricket graph. | Explicit availability change or selected subproblem requiring those capabilities. Do not power on, install runtimes or convert every model merely to fill an inventory cell. |

Empirical semantic selection, installed readiness, implemented adapters, deployed
services and live verification remain separate. F5 adds concrete discovery facts
and dependencies; it does not admit a CPU/GPU/TPU trial, override G1/G2 or expand
the original product into a surveillance pipeline.
