# Adil cricket discovery: research and challenge record

Date: 2026-11-28 (America/Los_Angeles). Research baseline: master
`c927165adc9705b6abc17b885ad878730bc5d6a5`, including PR #299.
Tracking issue: [#250](https://github.com/homeiac/home/issues/250).

G1 revision: this retains the original research at PR #301 head
`d4e98561b0c58a001a5972aa545b24d6dd04f957`, with the pilot/evidence clarification
below. The [registered outcomes and G1 resubmission](cricket-discovery-g1-20261128.md)
map that research to the later PR #302 contracts at `90c59ffa`. They are the current
discovery acceptance record. The original slice below is historical, already
implemented in unmerged PR #301; it is not authorization for another implementation.

Status: source inspection and primary-source research, reconciled with a distinct
independent challenger. This record selects a small implementation slice, not a
winning temporal model. It contains no new empirical accuracy, deployment,
canonical-publication or live-verification claim. Implementation and pilot results
must receive their own receipts at the exact tested source revision.

## Outcome and decision

The user needs useful, correctable Adil batting and bowling moments, including
fours, sixes, getting out and bowler-credited wickets. Run-outs and failed run-out
attempts remain distinct. Long videos need individual moments; short recordings
may already be useful whole clips. Originals, stable event IDs, full-video playback
and independent corrections to actor, role, outcome and bounds remain intact.

The selected first implementation separates unchanged pixel extraction from
changing transcript/context inputs and prevents a timed reaction from borrowing
an unsupported actor. It reuses saved artifacts for a bounded offline pilot and
does not change compute allocation. This addresses demonstrated code-level gaps
without assuming a new model is required for every source.

For unresolved long-video localization, compare one credible specialized temporal
route against the retained baseline. Detection and pose are established candidates
for subjects and movement; tracking is conditional on measured association errors.
They are not a mandatory pipeline. General VLM reasoning is reserved for evidence
gaps where it adds usable role/outcome interpretation or is demonstrably simpler.

## Decomposition and existing capability reuse

| Outcome slice | Existing path to reuse | Remaining question |
| --- | --- | --- |
| Discover relevant originals | Album inventory, captions, transcripts, saved answers and corrected events | Which sources actually lack useful evidence? |
| Find individual deliveries | Source-relative windows, proposal anchors and reconciliation | Does a specialized temporal method improve missed moments and edit effort? |
| Distinguish batting/bowling | Visible objects/posture and existing role proposals | Can denser movement evidence resolve silent or ambiguous clips? |
| Attribute the featured subject | Album-scoped batting rule, native face association, reviewed references | Is bowling identity supported independently at the relevant moment? |
| Suggest result | Timed speech plus visual aftermath and separate outcome field | Is the result observable, or must it stay unknown? |
| Present and correct | Existing review page, original toggle, editable bounds, undo and export | Do corrections survive the selected new evidence route and publication? |

A photo can support posture/activity, not temporal motion or delivery outcome.
The featured-batter rule is an owner/album assertion, never a face-recognition
result. A local track is neither a native face ID nor a named person.

## Baseline code evidence

These findings describe the inspected baseline; later implementation may change
the linked files. They are not measurements of deployed behavior.

- [`evidence.py`](../../scripts/knowledge-index/cricket/evidence.py) uses
  overlapping 30-second windows and eight sample positions per full window.
  Approximately 3.75 seconds separates those samples. Window coverage therefore
  does not establish motion coverage: a delivery can occur between sampled frames.
- [`prepare.py`](../../scripts/knowledge-index/cricket/prepare.py) keys preparation
  using the complete asset and audio/context payload. A transcript or summary
  change can invalidate unchanged pixel extraction. Separate extraction identity
  from assembled interpretation context, with explicit compatibility handling for
  previously saved evidence.
- [`worker.py`](../../scripts/knowledge-index/cricket/worker.py) caches proposals
  under a hash including prepared evidence, reference, kit and face context. Reuse
  successful artifacts while ensuring changed context invalidates its dependents.
  Saved answers already retain raw responses alongside proposals. The missing
  behavior was independently versioned reinterpretation without repeating inference.
- [`tracking.py`](../../scripts/knowledge-index/cricket/tracking.py) carries crops
  and checks a model assertion of same-scene continuity over a bounded interval.
  This is not detector-based multi-object tracking. Preserve its actual provenance.
- [`reactions.py`](../../scripts/knowledge-index/cricket/reactions.py) selects the
  first proposal having the sole role in a window, then copies its actor and
  identity basis to reaction candidates. Multiple same-role deliveries or players
  can make that transfer unsupported. Reaction meaning and actor association need
  independent evidence. Ambiguous association must not acquire a confident actor.
- [`ledger.py`](../../scripts/knowledge-index/cricket/ledger.py) already stores
  owner/album-scoped `default_batter` and `user_album_rule` provenance. Reuse this
  rule and its correction boundary instead of creating another identity authority.
- [`reconcile.py`](../../scripts/knowledge-index/cricket/reconcile.py) uses observed
  delivery anchors rather than padded clip bounds, tolerates limited anchor jitter
  and withholds ambiguous matching. Improved localization can move anchors enough
  to challenge matching. Preserve reviewed events and test split/merge ambiguity;
  do not silently transfer edits between adjacent deliveries.

The existing [operations runbook](../runbooks/cricket-highlights.md) and
[shared-workload checklist](../plans/cricket-shared-workload-checklist.md) describe
playback, corrections, export, native-face completion and publication. Historical
tests and pilot results are evidence to reuse, not fresh end-to-end acceptance.

## Primary-source methods and what they establish

| Method/source | Relevant capability | Local decision and limit |
| --- | --- | --- |
| [MediaPipe Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker?tab=Python) | Timestamped video landmarks with per-joint visibility/presence | Candidate movement evidence. Measure distant children, helmets and missing joints; pose does not establish identity or scored runs. |
| [Ultralytics tracking](https://docs.ultralytics.com/modes/track/) | Detection association; ByteTrack and BoT-SORT, including optional camera-motion handling | Add only if subject switching or temporal association is a measured problem. Freeze exact implementation/model profiles; documentation defaults are not a selected runtime. |
| [MMAction2 PoseC3D model zoo](https://mmaction2.readthedocs.io/en/latest/model_zoo/skeleton.html) | Published UCF101 skeleton-action checkpoint and compatible pose-sequence workflow | Credible pretrained route before inventing many pose-angle rules. A clip label does not supply actor identity or precise delivery bounds. |
| [CricTAL, ICCV workshop 2025](https://openaccess.thecvf.com/content/ICCV2025W/SAUAFG/papers/Moodley_CricTAL_Introducing_Temporal_Activity_Localisation_using_pose_estimation_to_identify_ICCVW_2025_paper.pdf) | Pose-based localization of cricket batting buildup, execution and follow-through | Supports investigating phase localization. Its batting-phase task does not establish bowling identity, fours/sixes, wickets or local phone-video accuracy. Model/data readiness remains unverified here. |
| [ActionFormer official release](https://github.com/happyharrycn/actionformer_release) and [official THUMOS14 detection summary](https://www.crcv.ucf.edu/THUMOS14/presentations/TH14_Detection_summary.pdf) | Temporal action localization; the THUMOS task includes cricket bowling and shot | Credible alternative for long footage. The released route requires compatible two-stream I3D features; upstream warns inference may exceed 10 GB and recommends at least 12 GB. Fit on a shared RTX 3070 is unproven; defer pending bounded readiness/resource review. |
| [SoccerNet action spotting](https://www.soccer-net.org/tasks/action-spotting) | Event timestamps evaluated within declared temporal tolerances | Transfer the evaluation distinction between event anchor and presentation bounds, not soccer labels or accuracy. No cricket model selection follows from this benchmark. |
| [PySceneDetect](https://www.scenedetect.com/features/) | Cut detection, including adaptive handling of camera-motion false cuts | Optional continuity-reset evidence. Cuts are not deliveries, and quiet intervals cannot be excluded merely for lacking cuts. |

A relevant published counterexample is confusion between cricket bowling and
cricket shots because they co-occur in the same scene. That supports separate
subject-role association rather than treating a scene class as the featured
player's role. It does not prove the same error rate for any candidate here.
[WACV 2020 supplementary evidence](https://openaccess.thecvf.com/content_WACV_2020/supplemental/Islam_Weakly_Supervised_Temporal_WACV_2020_supplemental.pdf)

No upstream benchmark demonstrates local cricket accuracy. Capability, readiness,
local empirical selection, implementation, deployment and live verification are
separate statuses.

## Independent challenge and disposition

The outcome researcher supplied the decomposition and source/code investigation.
A separate challenger first framed the original outcome independently, then
challenged that decomposition. The implementation owner reconciled these inputs.

| Challenge | Disposition | Design consequence / evidence |
| --- | --- | --- |
| Do not bundle detection, pose and tracking into the first pilot | Accepted; changes the initial research candidate | First slice reuses artifacts and fixes cache/association semantics. Add tracking only after actor-switching errors justify it. |
| A short original may already be the useful highlight | Accepted | Evaluate whole-clip reuse for short videos before requiring localization. Long/multiple-delivery recordings still require individual moments. |
| Padded bounds can conceal poor event localization | Accepted | Score delivery-anchor accuracy separately from ten-second pre-roll and aftermath usefulness. Reconciliation already distinguishes anchors from padding. |
| Compare cricket-specific phase localization and event spotting, not only generic VLMs | Accepted | Include CricTAL as a specialized phase reference and SoccerNet as an anchor-evaluation reference. Neither is asserted to solve the local task unchanged. |
| A reaction cannot inherit whichever actor appears first in a window | Accepted | Conservative association must preserve outcome evidence while leaving unsupported identity unresolved. |
| Pose/shot labels cannot prove scored runs or named identity | Accepted | Keep actor, role, result and timing evidence separate; photos cannot prove a delivery outcome. |
| Use ActionFormer immediately because it has cricket-related classes | Not selected for the first slice | Required feature compatibility and shared-device memory fit are unverified. Revisit with a concrete bounded readiness proposal if simpler routes leave temporal misses. |
| Choose a temporal winner from literature alone | Rejected as a selection rule | Holdout comparison is still required; the temporal route remains unresolved. |

The accepted decisions narrow the work without dropping requested outcomes. No
contract extension is treated as established merely because it appears here;
material schema/binder or shared-cache proposals require owner/reviewer review.

## Proposed bounded pilot

Freeze 12–16 originals, with private source hashes and a source-grouped split from
development/reference examples. Reuse historical examples as development cases;
do not silently relabel them as untouched holdouts. If available artifacts cannot
supply the declared strata, record the gap and limit the conclusion.

The cohort should include short clips, long uncut/multiple-delivery recordings,
ordinary deliveries, silent clips, helmets, camera motion, other players,
off-camera results, true dismissals versus attempted run-outs, and at least two
photos. These tags may overlap. Include rejected-window audits rather than only
known highlights. Do not infer current album scope from historical counts.

1. Replay retained artifacts through the existing interpretation path and the
   conservative reaction-binding change. Verify immutable extraction reuse across
   transcript/context changes. Keep replay outputs private and separate from live
   ledger/publication state. These are two separate proposed checks: preparation
   reuse/invalidation verification, and retained-answer interpretation/reaction
   evaluation. Only the first was run on the sixteen real sources in E27. Calling
   that preparation replay a semantic regression pilot overstated its scope.
   Real-library interpretation/reaction quality remains pending; synthetic worker
   regressions are separate compatibility evidence, not semantic labels.
2. Review complete source recordings for the held-out temporal comparison and
   record delivery anchors, actor evidence and outcome observability before scoring
   candidates. Maintain uncertainty where even full footage cannot establish truth.
3. Compare the retained sparse/whole-clip baseline with one justified specialized
   temporal route on the long/silent subset, only after coordinated resource
   admission. Check pose/subject visibility before depending on pose; add tracking
   only for an observed association gap. No equal-time model-family tournament is
   required.
4. Evaluate targeted residual reasoning only on remaining ambiguous role/outcome
   intervals. Reuse compatible evidence and preserve all failed/abstained cases in
   denominators. Score the entire selected workflow, including review cost.
5. Exercise actor, role, outcome and bounds edits, dismissal, undo and rerun against
   a backed-up test copy. Verify event identity and correction precedence through
   existing reconciliation and independent publication/readback paths before any
   deployment claim.

| Metric | Required reporting | Current status |
| --- | --- | --- |
| Time to first usable highlight | End-to-end elapsed time, including evidence availability and review | Unmeasured |
| Review/correction effort | Review seconds and edits by actor, role, outcome and bounds | Unmeasured |
| Accepted and missed moments | Full declared cohort, including ordinary/rejected windows and failures | Unmeasured |
| Wrong attribution | Wrong-person and wrong-role counts separately; unknowns retained | Unmeasured |
| Anchor accuracy | Error to reviewed delivery/run-up anchor; declared tolerance | Unmeasured |
| Usable presentation bounds | Required pre-roll where available, delivery inclusion, aftermath and boundary edits | Unmeasured |
| Resource cost | Decode/inference wall time, CPU time, memory, transfer and shared-pool effects | Unmeasured |
| Reuse | Retained artifacts, avoided extraction/inference, replay versus new work | Sixteen-source preparation replay passed; synthetic downstream-worker reuse passed separately at `d4e98561`; shared durable consumer reuse remains open |
| Correction durability | Stable IDs and effective fields after rerun, split/merge ambiguity and publication | Local compatibility tests at `d4e98561`; selected semantic route and live publication acceptance remain open |

The 4 Metal / 3 RTX / CPU 0 setting is the protected historical allocation, not
fresh headroom. The selected offline slice does not change it. Future inference
requires live inventory, peer reservations, one actuator owner, bounded execution
and the [shared-workload rules](../methodology/distributed-ai-performance.md).

## Shared-data boundary

Retain PostgreSQL/OpenLABEL canonical authority, actual native face IDs, explicit
multi-producer conflict handling and the existing `cricket-2` completion/readback
requirements. SQLite remains operational/correction input; Parquet/DuckDB and
future vector indexes are projections. Extraction keys exclude app/story policy;
interpretations record the evidence and policy versions on which they depend.

Preserve component polygons, physical-versus-depicted occurrence scope, reviewed
geometry-verified depicts relations, separate captured/depicted dates and places,
and collage chronology exclusion when shared observations are consumed. Never
attach the carrier's action/date to a depicted person. This first slice adds no
new canonical object/pose/track types or embeddings. See the
[shared vision contract](../architecture/shared-vision-evidence.md) and
[media publication contract](../architecture/media-workload-contract.md).
