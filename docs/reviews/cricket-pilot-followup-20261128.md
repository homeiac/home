# Cricket pilot and required follow-through

Date: 2026-11-28 (America/Los_Angeles). Status: packet prepared; no human review
result, extractor implementation or production telemetry is certified here.

Manager/playbook owner: `01a22334-71a9-75b1-a461-a7f40301aa39`.
Implementation owner: `01a2234f-7b69-78a1-99cd-3e11a4b32789`.
Cricket mentor: `01a21e26-bfbf-7522-acd5-513faf00800f`.
Knowledge Index integration mentor: `01a1f08c-ca6b-7f90-b7cc-f25aed8a9262`.

## Authorized pilot and evidence boundary

The implementation owner reports direct user approval for the proposed at-most-three
previously exposed DEV-video review pilot, with the user reviewing video and audio.
The manager acknowledged that work can proceed within the approved proposal without
another permission loop. The user separately instructed this manager to follow the
pilot, update guidance and preserve durable keyframe extraction/tracing obligations.

The packet reuses existing suggestions and records their provenance, observed versus
padded bounds, support/unknown states, original access and private corrections.
Human observations remain attributed to the reviewer. This is development feedback,
not a blinded holdout score or independent agent audiovisual ground truth. Current
source/access/custody correspondence must be verified for any real inputs used.
No live-ledger snapshot retry, new model/extraction run, service change or production
correction/publication follows from this scope.

## Open deliverables

These are carry-forward records for existing requirements, not a new schema or
permission to run a workload. The implementation owner owns delivery; the manager
checks closure and guidance changes, with domain/integration review as applicable.

| ID | Required deliverable and current evidence | Exit evidence and next milestone |
| --- | --- | --- |
| CP01 useful review packet | Packet prepared and archive integrity checked; user review and real correction/query round-trip pending. Existing suggestions are not validated facts. | Inspectable packet, verified source/access provenance and attributed feedback/corrections; state exactly which stored-query round-trip is exercised. At packet delivery, identify observed usability/localization/evidence gaps without inventing quality scores. |
| CP02 durable keyframe extraction | Required, not verified by PR #301's replaceable preparation cache or PR #306's synthetic adapter. Link [S01/S02/S04](../plans/shared-vision-evidence.md#durable-storage-and-query-acceptance) and the [storage design](../architecture/media-evidence-storage.md). | Actual selected frame bytes plus immutable source/profile-keyed manifests, decoded PTS/time base and transforms, selection/coverage reasons, verified readback and restart/downstream reuse without unnecessary decoding. Exercise crash/retry, retained-reference protection and deletion/access behavior within the admitted scope; retain existing native/canonical authority. At CP01 delivery, name the earliest bounded producer slice and only its actual storage/source/resource dependencies. Do not wait for a pose or LLM winner to specify independent extraction mechanics. |
| CP03 extraction tracing and controls | Required alongside CP02. S1's executed stage markers carry identity but have no OTel spans or elapsed timings and cannot close this item. Link S10 and [instrumentation acceptance](../../.agents/skills/shared-workload/references/implementation-coordination.md#build-diagnosis-and-tuning-into-the-selected-slice). | Timed, correlated actual queue/read/decode/select/write/readback spans, effective profiles, success/failure/reuse cases, resource observations and useful throughput/storage costs. Identify the measured bottleneck or explicitly unresolved cause. Verify bounded concurrency/threads/queues, backpressure, drain/cancel and rollback. Capacity trials require a protected baseline and highest safe shared allowance from current reservations, with admitted ceiling-first trials and reverse repeats; no arbitrary saturation. CP02's implementation proposal carries these tests, not a later telemetry retrofit. |
| CP04 reusable observations and queries | Pose/tracking/audio and typed query contracts remain open to the extent unimplemented. S1 verifies only disposable query mechanics. | Preserve applicable S01–S13 obligations and per-stage justification. Store selected observations and versioned interpretations separately; ordinary stored action/attribute queries require no new analysis. Pilot feedback informs the smallest needed next evidence stage, not a mandatory detector/pose/model bundle. |

CP02/CP03 stay visibly required even if CP01 succeeds entirely with retained data.
Model or human-review uncertainty blocks only the claims that depend on it. Before
another implementation slice, reconcile these rows with exact artifacts and named
owners/dependencies; reuse existing G3/G4 decisions where applicable.

## Findings already supported

- [S1 exact-head review](cricket-s1-g5-review-20261128.md) at `7bab9494` found and
  closed missing source-version completeness accounting. The regression covers
  claims present/absent and both query views; original passing tests and 100%
  coverage had not established that contract. The playbook now asks for that
  independent completeness test.
- [Readiness review](cricket-readiness-review-20261128.md) retains the failed agent
  playback checks and custody caveats. A named human reviewer is an explicitly
  authorized alternative for this DEV pilot, not proof the agent channel improved
  or permission to score an untouched holdout.

At each material pilot finding, retain the exact private artifact/commit, observed
behavior, affected contract, correction and verification. Update generic guidance
only from supported findings; retain failed evidence and distinguish proposed
changes from accepted contracts. Keep private media and corrections out of Git.

## In-progress owner report and guidance review

The implementation owner reported selected-source findings on 2026-11-28: three
previously exposed DEV videos total 507.426 seconds; authenticated selected-only
reads showed available owned videos, and original stat versions matched G1. No
live SQLite copy/read was used. The owner copied 25 selected-source answer windows
with hashes. The longest source has 30 suggestions dominated by a repeated scene
caption and lacks `delivery_start` anchors; four possible reaction-dismissal
proposals include an exact duplicate and inherit an album actor assumption. The
other two videos have zero proposals. These are owner-reported artifact findings,
not manager media inspection or verified action/identity/outcome labels. User
review remains pending; no accuracy or missed-highlight count follows from them.

Preparation bytes differed from the pinned G1 generation while original stat
versions matched. The owner retained both generations separately. A path-guard
failure was attributed to resolved/unresolved worker symlink comparison and fixed
within selected-source bounds; it is not evidence of actual source drift. Final
packet paths/digests and the custody receipt are still required at delivery.

Reusable lesson added to the playbook: count processed windows independently of
temporal event coverage and preserve source/preparation/response generations.
Repeated captions and empty proposals require reference review, not negative-truth
claims. This finding informs CP02 selection/coverage acceptance without choosing a
particular extractor, detector or hardware route.

A fresh read-only agent checked the changed skill/playbook against the original
durability/tracing requirements and pilot scope. It found no blocking contradiction,
unnecessary gate or unsupported completion claim. It independently derived that
CP02/CP03 remain paired delivery obligations and cannot close through CP01 or S1.
This is a guidance review, not workload or semantic validation. Markdown/link and
skill validation also passed; no diagram or runtime change is part of this update.

## Packet milestone and follow-through decision

Private archive: `~/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-28/three-video-review/`.
The manager read `milestone.md` and independently verified the four submitted
digests, all 47 manifest entries and private file/root permissions. Hash verification
read archived bytes without interpreting media or executing packet helpers; it does
not independently reproduce remote access checks, source truth or playback.

| Artifact | SHA-256 |
| --- | --- |
| `packet.json` | `c637fc017cc8c3512fd00bd138cce618c1fc65518345b4294e7eb495633814d6` |
| `receipt.json` | `87d732e4ed5808de670de3edb96c2d30cb3a76b342ba0f175e09dd6da2c06fec` |
| `manifest.json` | `d181a316b0caf42f1f3a20124c67a67ba9bbb60610d040902cb5f8aaf9640867` |
| `milestone.md` | `c8a279adbce842a0c9488a0a0e41fc9a07bb10fa787443b1b365b0c83ffedef3` |

Packet preparation is complete; human audiovisual adequacy, labels, useful bounds
and real correction/query round-trip remain pending. Private candidate IDs bind
answer hash and proposal index; production event IDs remain null. The historical
suggestions cannot override uncollected current corrections. No real input was
passed through S1's synthetic adapter. The packet records full-file reads separately
from emitted fields, including prepared JSON containing encoded frames; no claim
of unread or unexposed payloads is made merely because the output was filtered.

The owner proposes reusing adequate stored frames in the next producer/consumer
slice and introducing timings first in the existing evidence-assembly path. The
manager's reconciliation is explicit: user moment feedback governs event-specific
selection/adequacy, not independent manifest, timestamp-fidelity, restart and
instrumentation mechanics. Prepare the bounded CP02 proposal without an indefinite
wait for labels; preserve unknown time/geometry instead of relabeling requested
sample offsets as decoded PTS. Any needed new extraction has its own admitted
source/profile/resource bounds. Instrumenting assembly helpers is incremental work,
not CP03 completion: actual extraction read/decode/select/write/reuse spans and
controls accompany the producer implementation. No new execution scope is granted
by this reconciliation. The user-facing packet handoff can proceed now.

## CP02/CP03 bounded implementation admission

Subsequent decision: **approved for local implementation and generated-fixture
tests only**, under the existing durable-storage/S02/S04/S10 design. This named
scope supersedes the proposal-only boundary above; no real-media execution follows.
Implementation owner I submitted this bounded slice independently after the
carry-forward clarification. Human labels are not a prerequisite for its mechanics.

The manager inspected `cricket/evidence.py` at `7bab9494`: `extract()` seeks with
requested offsets and appends that offset to `actual_stamps`/`positions`, without
reading decoder PTS. Existing telemetry provides a local journal exporter. Reuse
those source/storage/telemetry seams while preserving production cache interfaces;
do not promote legacy offset metadata into observed timestamps.

Permitted scope: an isolated branch and temporary local fixture/output roots;
generated synthetic video totaling at most 30 source seconds; at most 64 retained
frames and 16 MiB of retained frame bytes; serial subprocesses with one decoder
thread, declared hard per-process deadlines and cancellation. Use the existing
local toolchain and a local/in-memory telemetry sink. Stop and report a missing
dependency rather than silently installing/downloading or using a live service.
No network, live originals, model/device/capacity trial, production database/schema,
service or resource-allocation changes. No merge, push or deployment is admitted
by this decision. Preserve the three-video packet and PR #306's reviewed scope.

Deliver immutable source/profile-scoped frame bytes and manifests, separate
requested offset from observed PTS/timebase, record orientation/geometry and source
version kind, and exercise reader retrieval. Test nonzero origin/VFR/rotation,
missing or failed timestamps, source/profile changes, zero-decode compatible reuse,
crash before commit, interrupted resume/corruption and same-fence reader/cleanup.
Keep native IDs, application identity and presentation frame IDs separate. Legacy
unknowns stay unknown; no canonical schema/store authority is created here.

Instrument actual source-read/decode/select/write/reuse/reader execution from the
first slice with OTel spans, elapsed/error/cancel outcomes, run/attempt/profile
links, bytes/frame counts and observable bounds. Assert captured spans and cleanup
on actual fixture paths, not only a mocked telemetry function. Report measured
fixture timings honestly; these do not qualify real-media throughput, production
bottlenecks, live tuning or semantic keyframe usefulness. Those CP02/CP03 obligations
remain open beyond this bounded implementation.

I owns implementation and exact-head test/trace submission; K reviews storage,
lifecycle and shared-authority boundaries; M reviews timing/presentation semantics;
G owns checkpoint acceptance. Reuse existing architecture/design and record only
the affected implementation delta. Submit the working code, failed/final fixtures,
retained artifacts and trace receipts for independent review; do not substitute
another general planning cycle for this admitted work.

## Draft producer review findings

The generated-frame implementation is under review in `cricket-frame-producer`;
there is no final exact-head acceptance in this entry. The domain mentor reports
three focused timing/geometry tests plus seven subtests passed against existing
generated sources, covering content-verified rotation and exact boundary selection.
The manager inspected the draft source; it distinguishes requested offsets from
observed PTS, rejects unsupported geometry and uses actual SDK spans through the
existing local telemetry journal. These observations are not final workload proof.

A separate manager auditor performed static review only and raised two P2 findings:
the fixture `ffprobe -show_frames` decoder omitted the one-thread bound, and newly
created store directories lacked containing-directory synchronization before
publication. Both were sent to the implementation owner for reconciliation and
focused regression coverage; closure requires the final code and evidence.

The same review distinguishes PNG blob identity from source/time sample identity
and notes that the FFmpeg span combines decode, selection, transform and encoding.
A later parsing/validation span cannot independently measure internal selection
cost. Updated storage S02/S04 acceptance and coordinated-work skill guidance now
require boundary/content fixtures, initial namespace durability and honest composite
span attribution. This promotes supported acceptance requirements, not a claim
that the draft fixes or all production observability obligations have passed.
