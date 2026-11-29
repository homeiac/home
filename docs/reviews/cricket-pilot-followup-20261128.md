# Cricket pilot and required follow-through

Date: 2026-11-28 (America/Los_Angeles). Status: pilot in progress; no human review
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
| CP01 useful review packet | In progress; user is temporal reviewer. Existing suggestions are not validated facts. | Inspectable packet, verified source/access provenance and attributed feedback/corrections; state exactly which stored-query round-trip is exercised. At packet delivery, identify observed usability/localization/evidence gaps without inventing quality scores. |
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
