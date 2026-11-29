# Cricket pilot and required follow-through

Date: 2026-11-28 (America/Los_Angeles). Status: packet prepared; generated-fixture
producer locally implemented/tested and reviewed. No human
review result, production extractor or production telemetry is certified here.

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
| CP02 durable keyframe extraction | Generated-fixture implementation at local `6972654c` accepted for bounded mechanics; full user outcome remains open. This is separate from PR #301's preparation cache and PR #306's synthetic query adapter. Link [S01/S02/S04](../plans/shared-vision-evidence.md#durable-storage-and-query-acceptance) and the [storage design](../architecture/media-evidence-storage.md). | Actual selected frame bytes plus immutable source/profile-keyed manifests, decoded PTS/time base and transforms, selection/coverage reasons, verified readback and restart/downstream reuse without unnecessary decoding. Exercise crash/retry, retained-reference protection and deletion/access behavior within the admitted scope; retain existing native/canonical authority. Real-media usefulness, consumer/authority integration and lifecycle binding remain to be verified. Do not wait for a pose or LLM winner to specify independent extraction mechanics. |
| CP03 extraction tracing and controls | Actual local SDK spans and bounded controls implemented alongside CP02; production bottleneck/tuning qualification remains open. S1's older stage markers are distinct evidence. Link S10 and [instrumentation acceptance](../../.agents/skills/shared-workload/references/implementation-coordination.md#build-diagnosis-and-tuning-into-the-selected-slice). | Timed, correlated actual queue/read/decode/select/write/readback spans, effective profiles, success/failure/reuse cases, resource observations and useful throughput/storage costs. Identify the measured bottleneck or explicitly unresolved cause. Verify bounded concurrency/threads/queues, backpressure, drain/cancel and rollback. Capacity trials require a protected baseline and highest safe shared allowance from current reservations, with admitted ceiling-first trials and reverse repeats; no arbitrary saturation. CP02's implementation carries these tests, not a later telemetry retrofit. |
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

## Initial exact-head producer review

Decision: **changes requested** at `683cb0918e9dd7db0ba6de00a57e80012972df60`.
The manager verified the four submitted source/report hashes and 114 private archive
entries at `cp02-cp03-generated` beside the pilot archive. It independently ran the
producer plus existing telemetry tests on the existing final/static generated
corpora: **38 tests plus 7 subtests passed**, 293 statements/92 branches at 100%.
No new corpus was generated. The existing pytest-asyncio configuration warning
remains. M confirmed the exact-head timing/presentation scope and four focused
tests plus seven subtests; other archive/coverage claims are not attributed to M.

The manager then reproduced a remaining P2 without media or subprocess execution:
create `anchor/new-parent/new-artifacts`, fail the first sync of `anchor` after
creating `new-parent`, then retry. Recovery returns success after syncing only the
descendant parents; it never settles the failed `anchor` sync. The independent
auditor confirmed this statically. The new initialization test exercises a failed
call but asserts directory existence, not recovery of ancestor durability.

Require a focused retry fix through an explicit trusted durable boundary and a
directory-only assertion of the necessary sync sequence. Do not treat pre-existing
ancestors after a failed attempt as proof they were durably published. Other
probe-thread, sample/blob identity and composite-span findings are resolved in
the inspected source; historical unbounded-probe receipts remain unverified.
The owner may correct and recheck this within the existing local scope; final
acceptance, external publication and broader CP02/CP03 outcomes remain open.

## Recovery re-review at `6972654c`

Superseding finding decision: **ancestor-recovery P2 closed; G5 integration review
still pending** at `6972654c4cb0fa86c0a953e8afd05234270e2650` on local
`codex/cricket-frame-producer`. The explicit caller-provisioned namespace anchor
bounds initialization/recovery; every descendant-parent edge is synced on each
attempt. The regression checks the actual ordered chain after failures at three
levels and rejects invalid anchors/depths. The caller's anchor durability remains
an explicit prerequisite, not an inference from directory existence.

Manager verification: inspected the narrow source/test/report delta and clean head,
matched all three submitted hashes, verified all 10 entries in the separate
`cp02-cp03-ancestor-recovery` archive, and independently passed two directory-only
tests plus seven subtests. No decoder or corpus generation was used in this recheck.
The independent auditor confirmed exact-head closure statically. M confirmed that
the unchanged timing/presentation/sample-identity review carries to this revision.
K's full storage/lifecycle/shared-boundary review remains pending alongside its
separate active task; no integration sign-off is invented.

The owner reports a combined final run of 39 tests plus 14 subtests, with 295
statements/94 branches at 100%, on existing generated fixtures. That combined run
is owner evidence; the manager's earlier combined run was 38/7 at `683cb091`.
The initial 10-sample/7-blob/97-span capture remains immutable historical evidence
at `683cb091`, not a new capture of the revised constructor. Recovery manifest:
`0b39bd7273a0e5b98245f28f387c070ecdc4e76dc98c2c362a0412bd2fe6e70c`.
Recovery receipt: `b070836bf243f714624b9b817e76fe375d396da1152fd82ae76b97f22cb03e07`.

This is actual generated-media extraction, immutable artifacts, readback/reuse and
SDK instrumentation under bounded local tests, not another unimplemented plan.
It still does not establish useful real cricket keyframes, production permissions,
tenant/deletion providers, canonical publication, long-recording efficiency or live
resource tuning. No push, merge, real-media execution or production scope follows
from closure of the manager's finding. Guidance records retain the failed versions
and distinguish namespace recovery from mere successful path creation.

## Local G5 decision after integration review

**Approved for the admitted generated-fixture mechanics only** at exact
`6972654c4cb0fa86c0a953e8afd05234270e2650`. This supersedes the pending-review
status above; it does not close the full CP02/CP03 user outcomes or admit G6.

K subsequently confirmed the clean exact head and supplied producer/test/report
hashes. Its static storage/lifecycle/shared-authority review found no blocking issue
in byte/envelope verification, profile/source/request identity, sample/blob
separation, PTS/geometry, reader/retirement/collection fencing, manifest-directory
durability before deletion and the bounded ancestor-recovery chain. It inspected
the relevant fixtures but ran no tests/decoders and read no private archives.
No shared-contract amendment was requested. M's domain review, manager verification
and independent auditor closure remain scoped and attributed as recorded above.

The manager accepts the local implementation and its declared experimental limits.
External publication, merge, real-media execution, production authorization/native
binding, retention services, canonical publication and capacity qualification remain
unadmitted. Injected access callbacks are not a deployed authority. Keep the human
pilot and future bounded real-evidence validation separate; do not describe this
decision as useful-highlight or fleet-scale verification. Practical findings are
reconciled into S02/S04, the storage design and the coordinated-work skill guidance.

## First human pilot feedback, November 29

The implementation owner reports the first user review of DEV-1: actor and batting
role identified, and the prompted moment explicitly adjudicated not out. The user
described informal introductory practice rules for that session. This is attributed
human feedback, not a manager media evaluation or an official-match ruling. The
prompted viewing window is not an exact event boundary. Continued participation
must not become a universal not-out inference.

The owner retained the private correction separately from the original packet and
suggestions. This advances CP01 from awaiting all feedback to partial human review;
further videos, precise localization and the real correction/query round-trip remain
open. No production correction, canonical publication or inference was reported.
The generic acceptance guidance now separates observation, scoped context/rules and
adjudication, with a context-changing counterexample instead of a new cricket heuristic.

### Motion evidence remains missing

The user next asked whether motion tracking demonstrates a batting motion. The
implementation owner inspected retained DEV-1 evidence without new extraction,
inference or live reads: all 30 suggestions lack non-null subject location,
tracking, pose/keypoints and delivery-start fields. The prompted candidates repeat
caption-based batting labels; one rationale describes holding a bat/stance rather
than an observed swing. The owner also distinguishes the existing sampled-crop
identity-continuity helper from a measured swing trajectory. No tracking evidence
was retained in these proposals.

This establishes a gap in retained motion/localization evidence, not absence of
the action. User-reviewed actor/role/outcome remains separate from measured motion
and exact boundaries. The next implementation proposal must address the requested
motion claim with adequate temporal evidence and explicit uncertainty; no particular
model or new execution scope is selected by this finding. Carry durable source-timed
frame/evidence reuse and actual-path tracing into that proposal. CP01's useful
localization and correction/query round-trip remain open; static activity labels
or the helper's name cannot close them. These are owner-reported findings, not a
manager inspection of private media or a semantic accuracy result.

### Sequencing correction following direct user instruction

The user then explicitly instructed the implementation owner to start scaling the
CPU-oriented motion work. Repeatedly recording the missing temporal evidence while
asking the user to locate moments was a sequencing failure, including in manager
guidance. The implementation owner reported starting a bounded motion-localization
implementation/pilot with targeted research/challenge and CPU-owner coordination,
reusing the durable producer and tracing design. This is execution intent under
direct user authorization, not a completed pilot or measured scalability result.
No broad discovery restart or new manager paperwork gate is required for that named
scope. Candidate motion, confirmed swing, identity and outcome remain separate;
existing resource ownership and production publication boundaries still apply.

### Multiple participants and existing schema seams

The user explicitly requires the shared life-stage-action model: separate scoped
people, timed actions and supported participant relationships. The manager verified
the merged `memory-acceptance/openlabel_album.py` action/role relations, native face
binder, card projection, validation and revision writer at `be6afb1`, and the cricket
adapter's reuse of that module. Photo marked-caption offsets are text positions,
not video timestamps. These seams do not by themselves implement anonymous temporal
track publication or make a track a native person ID.

Knowledge Index supplied branch-only `group_activity.py` observation, grouping and
reader seams plus projection verification from PR #307 at `98de2041`. Reuse their
participant/target semantics, not a photo-specific inference method or an assumption
that this branch is merged. The implementation owner also reported a challenger
finding that repeated-start decoding is unsuitable for its dense sampling approach
and selected chronological decoding. That is a proposed execution choice, not a
measured throughput result. Preserve observed clocks/geometry, durable selected
evidence and actual stage traces while measuring access-pattern costs. Multiple
people and independent actions must not collapse into a single scene-motion label;
unresolved associations stay explicit. CPU start remains coordinated with the photo
owner's current comparison window, without altering protected photo allocations.

### Target coverage finding from the serial pass

The implementation owner subsequently reports 14 chunks processing the DEV-1
timeline from 0 to 407.928 seconds and 33 unreviewed movement episodes. Continuity
reinterpretation reused saved poses in 0.252 seconds with no model or video-decode
calls. These are owner measurements, not independently verified manager results.
Processed timeline coverage does not establish action recall or sufficient subject
coverage: the owner found target-pose coverage in only 3 of 233 sampled frames in
one wide-shot window despite a visible batter.

A same-model tiled rescue recovered the target pose in three retained JPEG samples;
the owner then started a serial affected-window pass. This is provisional feasibility
evidence, not a motion/identity result. Retained JPEG reuse avoids original-video
decoding but does not eliminate new model work. Preserve the new input/tile profile
and geometry correspondence. Several children carry bats; the user's reviewed
identity remains scoped to the reviewed participant/window. The generic acceptance
rule now requires outcome-relevant subject coverage rather than aggregate extraction
counts. No fleet scaling or semantic recall is claimed.

### Located development moment and measured costs

The owner reports completed serial preparation: 177.37 summed wall seconds and
157.90 CPU seconds for 407.928 seconds of requested timeline union (433.928 seconds
including overlaps), with 3,261 distinct sampled PTS and 1,243 containing any pose.
Reported stages include person detection 66.24 seconds, composite decode 34.45
seconds and pose 29.14 seconds; these are not a complete exclusive stage sum or
a fleet-capacity qualification. Any-pose coverage is not target-person recall.

The owner inspected a retained sequence at 274.374–275.575 seconds showing bat
movement across the body, missed by the wrist policy, and prepared an original-audio
preview for user review. This is an exposed development counterexample, not an
independent semantic holdout or manager media verification. Region-flow version 2
took 4.91 wall/3.63 CPU seconds, left 123 of 232 camera fits unknown and ranked that
sequence eighth with false regions ahead. It is not a qualified top-three finder.
The reported 0.136-second hash-verified restart used fail-on-call decode/flow guards.

An independent source reviewer reportedly identified six issues, with fixes covering
body geometry, tiled envelope/runtime identity, flow dependencies and ranking reuse,
simultaneous-person suppression and optimization-safe invariants. Eleven synthetic
tests passed under optimized Python according to the owner; no full coverage or
production result is claimed. At this milestone code/report were uncommitted and
the private archive was being sealed; exact-head evidence remains pending.

The next demonstrated constraint is small-person localization/track geometry quality,
not evidence for increased CPU concurrency. Supported interactions, native binding,
real correction/query readback, canonical publication and production retention remain
open. The reusable decision is to compare useful outcome recovery and misses alongside
cost, and preserve cached observations independently from revised ranking policies.

The owner subsequently reported sealing a private archive of 4,206 files and
499,237,996 bytes, re-reading destination hashes/lengths and verifying restricted
permissions. It retains failed attempts, provenance, observations, preview, SDK
journals and an uncommitted code snapshot. The manager has not independently checked
that archive. Human feedback on the preview and exact committed source remain pending;
no worker process or model-server demand remained according to the owner. Raw media
and private payloads must not be copied into the public guidance repository.

### Human-confirmed practice swing

The owner subsequently reports that the user labeled the located candidate a
practice swing. The private correction binds the source and preview byte hashes;
the owner reports independent file readback. The user confirmed the activity, not
the owner-proposed exact interval. This is a positive batting-motion example and
a counterexample to treating motion as a shot from a delivery. It does not establish
ball contact, outcome or native identity. Earlier actor/role/not-out feedback remains
separate and unsuperseded; no canonical correction/query round-trip is claimed.

This exposed development example can inform acceptance fixtures but cannot become
an independent holdout. CPU extraction/reuse is working according to the owner;
tracking remains provisional with fragmentation, small-person localization and
false-region gaps. The human label validates this example, not automatic ranking,
album-wide tracking quality or additional capacity. The sealed evidence archive is
unchanged, with feedback retained as a separate versioned record.

The user then rejected the practice session as representative of the requested
match outcome and asked for a real-match source. The owner reports choosing the
next development candidate from cached visual setting cues rather than duration,
with current source/access checks before preview. Those cues do not by themselves
confirm formal rules or an outcome. Duration-only selection was inadequate; retain
the practice evidence as a separate counterexample and assess the requested setting
directly. This targeted selection creates neither a new holdout nor a quality result.
