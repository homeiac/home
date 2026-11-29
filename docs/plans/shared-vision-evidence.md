# Shared vision evidence delivery plan

Date: 2026-11-28 (America/Los_Angeles). Status: design only; all implementation
gates below remain open. This expands the shared playbook for life-stage-action,
cricket and pet consumers. It does not replace existing runtime ownership or claim
that historical backfills have these new features.

[Architecture and tool choices](../architecture/shared-vision-evidence.md) ·
[Scaling playbook](../methodology/distributed-ai-performance.md) ·
[Cricket integration checklist](cricket-shared-workload-checklist.md)

## Small implementation slices

Begin with **V00: outcome research and independent challenge**. A research agent
compares problem decompositions and evidence routes; a separate agent independently
frames the original request and challenges the recommendation. The owning agent
records responses, changed assumptions and discriminating experiments before
selecting methods. Compare outcome quality and correction effort, not only model
speed. No hardware/model family is a default. The draft V01–V07 capabilities below
are available slices; V00 may omit, reorder or replace them with a justified design.
Use established task-specific methods as baselines: detection/pose/tracking for
subjects and movement, existing metadata or transcripts for facts already present.
Compare a different model family when it addresses a real gap or plausible outcome
advantage; no equal-time tournament across all methods is required.

V00 must also identify the earliest useful bottom-up producers, their shared consumer
uses and small representative quality/cost qualification. Once a producer is adequate
and authorized, V01–V03 evidence production and its V07 scaling can proceed while
V04/V06 interpretation experiments consume completed partitions. Do not make solved
highlight semantics or every future correlation a prerequisite to durable extraction.
Assess motion/person/face tracking and audio transcription early for cricket, reusing
existing results and separating expensive identity recognition from anonymous tracks.
This is a dependency/sequence requirement, not permission to bypass source, quality,
storage, resource or publication contracts or to run every possible extractor.

Use V01–V07 as planning identifiers, not GitHub PR numbers. Keep each slice behind
its own capability flag. Preserve live ledgers, corrections and publication paths;
back up and restore-test state before schema migration. Record actual source/PR,
local tests, deployment and independent live readback separately for each slice.

| Slice | Deliverable | Required acceptance evidence |
| --- | --- | --- |
| V01 | Shared artifact/moment/evidence/correction contract and existing-result adapters | Two apps reuse exact durable evidence; manifests, reference-protected retention, source deletion, restore and crash/lease fencing pass the storage gates below |
| V02 | Selected decode/detection/frame selection adapters, if justified by V00 | Exact selected bytes retained; actual orientation/PTS and seek distinction on variable-rate video; full-duration coverage, quiet-window audit, children/helmet/pet recall and interrupted resume |
| V03 | Durable pose/motion/track evidence and query projections | Versioned skeleton/time/coordinate semantics, missing joints and track gaps round-trip; typed queries work without new inference; no track ID becomes a native person/face ID |
| V04 | Shared life-stage/cricket/pet interpretations and stored action index | Action queries return originals and stored intervals/outcomes/direction without model calls; corrections, component/depiction scope, coverage and publication gates pass |
| V05 | Embedding registry and checkpointed pgvector ingestion | Exact-space compatibility, bounded batches, valid vector dimensions/values, retry deduplication, access/deletion propagation, no encoding during an index rebuild |
| V06 | Hybrid retrieval and repeatable what-if views | Live joins hydrate current facts; historical runs pin facts but enforce current access; promotion checks newer corrections |
| V07 | CPU/GPU and database scaling profiles | Matched quality/coverage trials, peer budgets, combined finish-time improvement, ANN recall/latency comparison, rollback and independent readback |

For this candidate decomposition, V02 depends on V01. V03 builds on V02; V04 can first reuse existing compatible
evidence while V03 is incomplete. V05 depends on V01 and selected artifacts, not on
completed cricket outcomes. V06 uses V04/V05. V07 qualifies each implemented stage
before capacity promotion; it is not permission to deploy all stages together.

## Durable storage and query acceptance

The [storage design](../architecture/media-evidence-storage.md) makes these
implementation gates, not follow-up polish. For each selected evidence stage, plan
the existing-format adapter, immutable output, consumer queries, retention and
operating controls alongside inference. Owners must record dependencies and the
exact acceptance evidence below; absence of a selected pose stage does not waive
durability or action-search correctness for the route actually used.

Audio uses the same occurrence/attribute/lifecycle contract as visual evidence.
Exact segment timing, diarization/transcript/sound-event provenance and query
projections are required for selected audio analyses; adding audio does not mandate
retranscription or any particular tone/event model.

Apply the playbook's generic
[acceptance derivation](../methodology/distributed-ai-performance.md#derive-acceptance-from-the-analysis-outcome)
to each consumer. S01–S13 are current worked requirements, not an exhaustive list
to copy into unrelated analyses. The researcher must discover additional questions,
relationships and counterexamples from that consumer's outcomes and evidence.

Implement the smallest useful vertical slice: durable selected artifact and manifest
publication; one selected evidence adapter and compatible typed projection; action
enrichment and model-free retrieval; then additional consumers/layouts as justified.
Use the outcome research and challenger findings in the storage design rather than
inventing a new pose format. Compare physical row/array/chunk layouts against real
queries before scaling. All gates below are currently open.

| Gate | Required fixture and evidence |
| --- | --- |
| S01 durable reuse | Cricket and life-stage consumers read identical retained frame/pose/track inputs. App/identity-rule changes preserve compatible observations; a downstream-worker test proves zero decode/pose calls and no accidental model-cache miss. New inference inputs invalidate only dependents. |
| S02 source/time fidelity | Variable-rate video, rotation, nonzero stream origin, repeated PTS and seek mismatch preserve exact observed PTS/time base, sample identity and transforms. Test exact/just-after selection boundaries with rational tick conversion and verified filter time base; asymmetric content verifies rotation direction, actual output dimensions/fit rounding and declared support or rejection of aspect-ratio/display-matrix transforms. Still images cannot satisfy temporal predicates. |
| S03 pose/track formats | Versioned COCO-compatible, different human-joint and animal-skeleton fixtures preserve named joints, visibility versus confidence, unknowns, coordinates and gaps. Used adapters round-trip; unsupported conversions fail explicitly. Model track slots never become person/native face IDs. |
| S04 storage lifecycle | Crashes during store-directory initialization and before/after manifest commit, concurrent reference creation/GC, expired staging and restore leave no ready missing blobs or deleted referenced artifacts. Validate the storage backend's namespace durability, including parent-directory persistence for new file-backed stores. Native frame/face IDs survive app/cache rebuilds. Source deletion/revocation prevents resurrection through backfill or historical projections. |
| S05 query equivalence | Frozen SQL and implemented columnar projections return the same owner/scoped pose/action results and source revisions. Rebuilds retain corrections and execute zero extraction/inference; record freshness/watermarks. Columnar export may be deferred with an owner until a consumer requires it. |
| S06 model-free action retrieval | “All videos with bowling action,” “Adil bowling,” and batting/bowling filters return distinct originals and all matching stored moments. Disable model/decoder access and verify zero decode, pose, tracking, action, embedding or LLM calls, including cold query caches and missing indexes. Vocabulary aliases and filters resolve without an LLM; unknown/unindexed actions report gaps. |
| S07 bounds, direction and outcomes | Reviewed fixtures validate bowling/batting start/end under declared boundary profiles, separate padding and aftermath, leg/off/straight/unknown relative to batter/field, nullable scoped runs, dismissal/catch linkage and bowler credit. Test adjacent deliveries, camera reversals, both handednesses, off-camera ball, appeals and run-outs; no cross-delivery attribution or unknown-to-zero conversion. |
| S08 completeness and corrections | Action/technique coverage distinguishes valid-negative, partial, unprocessed, failed and stale sources; full-recording holdouts measure misses. Correcting action/direction/actor/outcome makes a result enter the new filter and leave the old one through effective predicates/overlay, or explicitly marks the view stale/unavailable. Hydration alone is insufficient. Pinned experiments retain facts with current access checks; unverified proposals remain separate. |
| S09 query/storage scale | Declare query/freshness/storage budgets; record p50/p95, bytes/rows scanned, ingest/WAL and amplification, bytes/source minute, schema/version counts, refresh/GC/restore costs. Compare selected joint-row versus array/columnar layouts at representative sizes under ingestion; no unmeasured query-friendly claim. |
| S10 observability and controls | Actual extraction/persistence/projection/query paths carry correlated traces, timings, reuse state and matched resource evidence. Bounded concurrency/batches/queues, backpressure, drain and rollback work at safe boundaries. Live tuning still requires protected baseline, current reservations and existing admission/repeat gates. |
| S11 technique and same-delivery joins | “Adil fishing” and “Adil fishing and getting out” use persisted rubric-versioned technique labels and the same-delivery dismissed-batter link with zero query-time model/LLM calls. Reviewed fixtures include a justified reaching shot, ordinary off-side shot, occluded ball, unrelated later wicket, another batter out, Adil catching and an appeal. Unsupported technique/outcome linkage abstains; corrections change filter membership without rerunning unchanged pose. |
| S12 audio and typed attributes | Validate numeric/enum/reference types, units, targets, cardinality and timed values on independently addressable sections/utterances. Stereo/resampling/VAD gaps, clipped utterances, offset/drift and overlapping speakers retain exact source mapping and explicit export precision loss. Distinguish within-recording speaker clusters, cross-recording voice matches and reviewed person mappings; repeated local labels, unknown/conflicting matches and split/merge corrections must not fabricate identity or misattach content. Anonymous-voice and later person-filtered queries use current mappings; with analytical endpoints disabled, mapping/attribute corrections change membership without repeating compatible ASR/diarization/voice extraction. Local speaker IDs do not become people; acoustic measurements do not become tone judgments. |
| S13 cheering and multimodal retrieval | “Highlights with lots of cheering” uses stored sound-event spans, deduplicated duration/coverage and declared intensity/rubric scope linked to the correct moment. Loud music/commentary, gain changes, clipping, unrelated later cheers and missing/silent/unprocessed audio are counterexamples. With analytical endpoints disabled, tone/cheering queries make zero ASR/diarization/audio-feature/sound-model/LLM calls, including cold caches. Normal client playback remains available. |

S12 also exercises source-backed automatic attribution: a clear self-introduction
may name its own speaker cluster without mandatory manual labeling. Fixtures must
separate another person's introduction, mention/quotation, ambiguous recognized
name and later cross-recording match; preserve exact claim/span provenance and
correction state without creating a native person ID. A corrected name or rejected
match changes only dependent query membership and retains original observations.

Across entity-bearing modalities, include namesake/alias fixtures: two opaque entity
references share a display name, the user explicitly separates them and supplies
different aliases, and later name-based matching cannot merge them. Updating an
alias changes effective display/search behavior without transferring observations,
upgrading attribution confidence or repeating compatible feature extraction. The
separation assertion and any explicit superseding correction retain provenance.

Correction fixtures also cover a rejected interpretation reappearing in a copy or
export: verified source-version and measured interval/region correspondence must
carry correction provenance to the supported overlap, preserving drift/uncertainty and
leaving adjacent unrelated material unchanged. A new asset ID must not evade the
correction; unverified correspondence remains unresolved rather than a broad transfer.
Include a derivative retaining the exact span but removing relevant surrounding
context: preserve the rejection record, withhold automatic decision transfer until
its task/claim/context applicability is reassessed, and do not silently reinstate
the rejected interpretation.

Outcome accuracy is evaluated separately from schema/query equivalence. An action
index can faithfully return wrong model labels; holdout recall, false positives,
actor/direction/outcome correctness and boundary quality must also pass. Record
proposed, implemented, locally verified, deployed and live-verified status separately.
Neither this design nor PR #301's local cache-reuse checks close S01–S13 as a whole.

## Evaluation cohorts and accounting

Evaluate the simplest established baseline that fits each outcome, then compare
credible alternatives for unresolved gaps. Options include existing retrieval/contact
sheets, speech/rules, temporal vision and targeted multimodal analysis. Include whole-clip reuse
for short phone recordings and interval spotting for continuous recordings. Measure
time to first useful clip, total review/correction effort, accepted/missed moments,
attribution and boundary edits. Add stages only when ablation shows useful marginal
gain; shared subject matter does not require the same inference sequence.

Freeze a private mixed cohort: still photos, long uncut videos, variable-frame-rate
clips, crowded/occluded people, young children, helmets, motion blur, silent cricket,
ordinary deliveries, known highlights, similar-looking dogs, cats and no-animal
negatives. Keep training/reference galleries separate from holdouts. Sample windows
the cheap selector rejected; reporting only selected keyframes conceals misses.

For each selected stage, record applicable diagnostics: detector recall, pose coverage/visibility, track ID switches,
face-to-body errors, individual-pet false matches/unknown rejection, action recall,
keyframe coverage and final actor/action correctness. “No result” and failures stay
in denominators. Classification confidence thresholds require calibration on these
tasks; do not transfer the pet threshold to human recognition or cricket.

Measure CPU seconds/source minute (photos separately), wall time, peak memory,
bytes decoded/transferred, reusable-artifact hit rate, newly computed evidence,
expensive calls avoided and verified app output. Count shared extraction once;
different apps can each publish a new interpretation without pretending they each
performed new inference. Preserve production versus evaluation counters and the
existing OpenLABEL publication/readback gate.

## Component and depiction acceptance

V04 acceptance also preserves the existing photo ontology on collages, printed
photos and screens. Use fixtures with a collage spanning several years, a person
holding a photo of another person and a video-call participant. Verify parent/panel
polygons and stable occurrence scope survive reuse; collage originals remain excluded
from the growing-up chronology; component/depiction dates and places remain distinct
from carrier capture/file metadata, including unknown dates. Require reviewed,
geometry-verified `depicts` relations, reject overlap-only associations, and ensure
the holder's action is not assigned to a depicted face. Correcting a component date
or depiction relation must update affected life-stage/search views without rerunning
unchanged pixel extraction. These preserve existing contracts, not new model stages.

## Pet migration and individual identity

First adapt the existing Waffles YOLO/CLIP/classifier outputs to the common manifest;
do not replace its classifier merely to introduce sharing. Capture per-crop vectors
with exact preprocessing/model identity if the runtime exposes them. If old vectors
were not retained, record a bounded one-time extraction gap rather than inventing
cache hits. Preserve native assignments, reviewed recovery and owner confirmations.

Evaluate optional DINOv2/MegaDescriptor or new reference galleries in shadow mode.
Include multiple animals per photo, clipped bodies, similar dogs and unknown pets;
whole-image similarity can match backgrounds instead of the animal. Gallery updates
can rerun classification on retained compatible crop vectors. Changed detector/crop
or encoder requires only its dependency subtree. A human pose model does not supply
animal joints; animal posture is a separate later profile if a story use case needs it.

The pet runbook records shutdown after the historical work. Adoption needs an
explicit resumption decision under that workload's operating policy; this design
does not restart workers, enable scans or change prior cloud-sharing scope.

## Completion checklist

Each conditional capability below closes as implemented and verified, or as
deferred/rejected with its V00 rationale, evidence and revisit trigger. Do not force
pose, tracking or embeddings into a workload merely to check a box. Future pgvector
capability planning remains in scope even if no current query justifies deployment.
Outcome quality, access, durable corrections and canonical publication gates remain
mandatory for every selected route. Outcome metrics apply to every candidate;
stage diagnostics apply only to stages it uses.

- [x] V00 research/challenge: two distinct agents supplied alternative decompositions; responses are recorded in the architecture.
- [ ] V00 selection: representative comparisons support chosen methods; no winning production approach is claimed yet.
- [ ] V01: durable artifacts, reference-safe lifecycle and cross-app deduplication implemented and verified.
- [ ] V02: selected detection/keyframe approach compared to alternative outcome-solving paths.
- [ ] V03: photo pose and video motion/tracking evidence verified without identity invention.
- [ ] V04: life-stage, cricket and pet consumers reuse evidence with correction precedence.
- [ ] V05: encoder versions inventoried and pgvector ingestion/readback demonstrated.
- [ ] V06: exact hybrid search and saved what-if runs pass access, freshness and deletion checks.
- [ ] V07: accepted CPU/GPU profiles and future database tuning receipts recorded separately.
- [ ] S01–S13: applicable durable-storage, semantic-query, technique/outcome, audio/attribute, lifecycle and operating gates above verified; explicit owned deferrals for optional formats/stages.

For pgvector, retain an exact-search baseline, frozen queries and separate human
relevance labels. Compare ANN profiles at representative sizes/selectivities while
encoding, publication and interactive search run together. Adopt only when the
declared retrieval quality, latency, freshness and peer budgets pass; a faster index
with missing owner-filtered results fails. Preserve an old read generation for
rollback and prove index-only rebuilds issue zero image-encoding requests.

For compute placement, follow the existing maximum-first bounded experiment,
reverse repeats and 5% selection rule after inventory/peer reservations. Freeze one
model/extraction profile within each capacity sweep. A model change gets its own
quality comparison before concurrency tuning. Add ready work only when downstream
storage/publication can keep up; GPU availability cannot bypass peer leases.
