# Cricket rough enrichment

The campaign covers the frozen 633-video cricket-album inventory. Piglet owns
source admission, clip tasks, leases, retry disposition and PostgreSQL publication.
Optional Mac workers execute independently claimable tasks through Daft. The source
index, face passes, action library and their existing queues remain separate.

## Processing contract

Reuse native retained frames, person detections and supported poses. Fill missing
pose observations with the previously qualified YOLO11n pose model on Mac MPS,
binding each result back to its original person box. Upstream BoT-SORT supplies
source-local tracks; unmatched detections remain frame-local observations. Track IDs
are not people or Immich identities. Sparse retained samples are not dense original
frames, and the composed baseline six-second windows are not precise action bounds.

Each clip gets its own role, face-visibility and visible-attribute candidates.
Independently claimable actor batches retain complete scene context. A video's own
terminal clips unlock its summary tasks; another video's progress is not a barrier.
Video summaries assess supplied witnesses and candidate clip outputs jointly; they
do not average scores or count overlapping views as independent support.

Confidence is an explicit, uncalibrated model self-assessment. Unknown or rejected
claims have no usable numeric confidence. Names, canonical face identities, contact,
precise release and whole-video clarity are not inferred from these observations.
No new action-classifier calls are required to admit rough candidate enrichment.

## Authority and recovery

The component tables and current-source view live in the existing
`household_video_action_evaluation` schema. Native source/version/content/binding
checks precede admission and publication. The host reconstructs provider image views
from authoritative retained pixels and validates the complete observation mapping.
Immutable files are fsynced before the database ACK; a fresh connection reads back
the committed digest. Exact committed replay recovers a lost ACK; changed replay
bytes are rejected.

Lease expiry means execution is uncertain. It does not authorize another provider
call. Worker recovery checks the launched process group/session and attempt-path
arguments, retains partial bundles, and isolates ambiguous attempts while unrelated
eligible work continues. Completed local bundles are published without inference.
Only incomplete preparation can enter the bounded preparation retry policy.

`install_rollout.py` freezes a campaign. `upgrade_rollout_server.py` is specifically
the initial idle coordinator upgrade: it refuses owned attempts and unexpected
prior service revisions. It is not a general rolling-upgrade tool.
`upgrade_daemon_telemetry.py` replaces only the rough coordinator's intake/join
daemon, with a prior-service path fence and rollback. Worker inference and per-call
API processes retain their immutable paths. Summary admission creates a real span
on the prepared source trace and propagates its carrier into the new video task;
background SQL outside an operation creates no unrelated root trace.
`freeze_worker_revision.py` freezes worker-only recovery changes while preserving
the processing producer pins. `install_mac_workers.py` installs disjoint LaunchAgents.
These survive chat closure; login-free Mac reboot recovery is **not qualified**.
Piglet state remains durable when the optional Mac is absent.

Use the existing inventoried Piglet transport and protected PostgreSQL service.
Do not copy credentials, seed the unrelated text-reconciliation Luna queue, or stop
baseline workers. Existing ChatGPT subscription authentication is reused in place.

## Observability and verification

`bootstrap_otel.sh` installs a pinned telemetry overlay without mutating the MPS
runtime. Actual SDK spans record source reads, ROI preparation, MPS prediction and
synchronization, tracking, clipping, provider requests, claim binding, transfer,
view reconstruction and database operations. SQLite journals retain failed exports;
supervisor drains retry telemetry without repeating model work. OTLP delivery is at
least once: deduplicate trace/span IDs before counting or summing observations.
Provider-internal queue and GPU timings remain unknown.

`read_rollout_trace.py` verifies exact served Tempo trace IDs. `summarize_trace.py`
deduplicates IDs and reports inclusive measurements, never exclusive self time or
an additive sum of nested/parallel spans. `verify_rollout_publication.py` exercises
actual completed replay, changed-manifest rejection and current-source PG/host
equality without repeating inference.

The [video dashboard](https://grafana.app.home.panderosystems.com/d/household-video-daft)
shows pipeline stages beside the selected nested waterfall. The
[executive dashboard](https://grafana.app.home.panderosystems.com/d/knowledge-index)
includes the workload, accountable owner, backend and fresh owned tasks. Owned
tasks are not process occupancy. Source completion is distinct from clip results,
attribute claims and accepted actions. No reused-source credit is currently claimed.
The fixed denominator includes blocked custody. ETA is unavailable without fresh
useful source completions. A separate read-only timer exports graph and source-rate
metrics; both its clock and the coordinator clock gate those values.

`read_served_dashboard.py` retains served dashboard JSON and real Prometheus query
results. Run the shared layout checker on that JSON and visually inspect the expanded
trace and readable graph. Offline layout checks do not establish deployment.

## Rollout evidence, 2026-12-04

The initial inventory found 608 stage-bound retained manifests and 25 missing
custody outcomes. The first preparation processed 275 retained frames, reused 46
native poses and made 1,978 MPS gap-fill calls. Its actual Conv2d boundaries were
MPS/MPS/MPS. This is sampled input coverage, not detection recall or role accuracy.

The first published clip contains four evidence frames, six anonymous actor
candidates and 60 attribute slots. An independent read-only PG and host check
confirmed all input/result bindings and score masking. It is one completed clip,
not a completed video or a calibration study. Subsequent preparation tasks were
claimed and committed by the supervisor without chat dispatch.

Private source/version/profile, execution, review and query receipts remain under
the durable rough-vision rollout roots on Mac and Piglet. The processing profile
starts `07b6e28b7469a73e`; first clip digest starts `dc6e0ad0ea49c3a9`.
The actual source trace is `05d938ccc27768ab0a7696bdbea647e7`.
Playbook guidance merged in PR #434; dashboard implementation merged in PR #436.
Rendered layout corrections are tracked by PR #437. Full campaign completion,
login-free reboot recovery and the unmeasured provider-internal stages remain open.

Trace serving exposed a separate resource fault: Tempo reached 1,022 MiB under its
1 GiB limit, with four restarts and a retained OOMKilled termination. The node used
5,088 MiB (20%); allocated memory limits were 9,008 MiB (35%). The scoped GitOps
repair requests 512 MiB, allows 2 GiB and sets Go's soft limit to 1,600 MiB. This is
a measured initial repair, not a capacity maximum. Verify fresh serving, memory
and restart history after adoption. No compute worker restart is required.
See [Tempo memory guidance](https://grafana.com/docs/tempo/latest/configuration/#memory).

PR #438 merged the runtime and memory repair. Fresh independent Kubernetes and
Tempo readback verified adoption, the actual Go soft limit, and preservation of
the earlier source trace. A later owner check saw 768 MiB and zero replacement-pod
restarts; this short observation is not long-term stability proof. Slots three and
four each committed a fresh clip and autonomously claimed another. No completed
video was present at that observation. `record_rollout_milestone.py` seals fresh
native source/task counts and per-owner completions with exact review links.

Registration preceded rollout implementation, after read-only intake. Earlier thin
slice development was not retrospectively preregistered. Independent review closes
specific tested guards, not blanket semantic or production qualification.
