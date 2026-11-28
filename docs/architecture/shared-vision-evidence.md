# Shared vision evidence for life-stage-action

Date: 2026-11-28 (America/Los_Angeles). Status: proposed architecture; no new model,
database extension, extraction service or worker allocation deployed by this change.

Life-stage-action, Adil cricket highlights and pet stories consume the same media
evidence. Cricket specializes the action vocabulary, temporal sampling and outcome
rules. It does not justify a separate decode, recognition or embedding pipeline.
Expensive observations are durable, versioned data. Applications compose stories,
rank candidates and try alternative rules against that data.

The outcome determines which observations are necessary. Apply the playbook's
researcher-and-independent-challenger process before selecting stages or hardware.
This document is a reusable capability design, not a CPU-first, vision-first or
LLM-first prescription. An app can solve a query using existing facts without
running detection, pose or encoding. Add a stage only for a demonstrated evidence
gap; cache and reuse its results when it is justified.

Use established methods suited to the subproblem as research baselines. For cricket
subjects and movement, detection, pose and tracking are simpler, purpose-built
starting points than asking a general model to infer everything. Their maturity
does not by itself prove a four, six or dismissal; outcome semantics may need audio,
aftermath or targeted multimodal reasoning. Investigate those gaps rather than
requiring an equal contest among every model family.

[Scaling playbook](../methodology/distributed-ai-performance.md) ·
[Delivery plan and acceptance gates](../plans/shared-vision-evidence.md) ·
[Canonical media contract](media-workload-contract.md)

The [durable storage and query design](media-evidence-storage.md) specifies
keyframe/pose/track retention, typed schemas, action retrieval, existing format
adapters and lifecycle gates. These are required acceptance criteria for selected
stages, not deployed capabilities.

## Review findings and outcomes

The cricket plans emphasize VLM windows, transcripts and native faces without
first comparing decompositions of event localization, actor attribution, outcome
evidence and clip presentation. They also omit a reusable detector/pose/tracker
option. Scaling only the existing VLM path narrows the search prematurely; replacing
it with a mandatory vision stack would repeat that mistake. The inspected
Waffles worker already separates YOLO animal crops, CLIP embeddings and its fitted
classifier. Its earlier CPU/Metal work is a starting implementation, not evidence
that every new model or cricket scene will perform well.

The photo platform already separates PostgreSQL facts from Parquet/DuckDB reads.
The shared media contract already requires stable occurrences, OpenLABEL revisions
and independent readback. Extend these boundaries instead of creating another
canonical annotation database. The inspected app paths do not establish a shared
pgvector embedding pipeline; neither a Postgres image containing an extension nor
Immich's native smart search proves that our derived evidence is encoded there.

Repository evidence: the cricket design and feature plan in this checkout;
`scripts/immich-pet-tagger/per-worker/worker.py`,
`scripts/knowledge-index/photo_enrichment/search_index.py`, and
`docs/plans/photo-memory-platform.md` in the inspected `immich-pet-tagger` checkout
at `da5b784ccb85f2c7117410ce6c4256ee29b7c2f6` plus its existing working files.
The pet runbook's final section records deliberate worker shutdown; earlier worker
counts are historical. Inspect current state before any future admission.
OpenMemory's repository helper could not connect to its local endpoint during this
review. No prior memory result or new live benchmark is claimed.

| User outcome | Design response |
| --- | --- |
| Find relevant family actions and cricket moments with usable timing and attribution | Compare evidence/rules, event models, vision and multimodal methods per outcome; retain only justified stages |
| Try new stories and identity corrections without analyzing all originals again | Immutable evidence plus separately versioned assertions, corrections and app views |
| Grow semantic search without disrupting ingestion or losing provenance | Versioned embeddings, bounded pgvector ingestion and independently tuned retrieval |

## Evidence and interpretation pipeline

The initial reusable unit is an addressable asset or moment, its supporting
evidence, uncertainty and corrections. Compatible features can be shared when
consumers need them; a feature warehouse is not a prerequisite to useful clips.

### Research and independent challenge record

On 2026-11-28, separate outcome-research and framing-challenger agents examined the
original highlight request. The researcher proposed locate → attribute/classify →
play/correct, comparing retrieval, speech/rules, structured temporal vision and
direct multimodal analysis. The challenger independently emphasized recording-aware
navigation, anonymous event spotting, scoped role assertions and human-guided
trimming. Their synthesis changes this design as follows; no comparison was run.

| Challenge | Disposition and design consequence |
| --- | --- |
| A mandatory detector/pose/embedding chain repeats the LLM-first mistake | Accepted: stages are optional; select by marginal outcome gain, not presumed cost |
| Existing retrieval or contact sheets may already locate useful moments | Accepted: include a reuse/assisted-curation baseline and measure user review time |
| Phone clips and continuous innings need different segmentation | Accepted: stratify by recording structure; whole-clip selection and interval spotting compete |
| Interesting moments can be found before naming the actor or knowing the result | Accepted: keep interval, actor, role and outcome independent; retain unknown fields |
| One scoped declaration could resolve a spell or innings | Candidate experiment only: preserve explicit scope and preview/undo; never silently widen a correction |
| Shared data does not require a shared inference sequence | Accepted: share addressing, provenance, corrections and compatible evidence; allow distinct producers |
| Additional vision, embeddings or VLM stages may not improve the product | Unresolved empirically: require ablations against held-out recall, attribution, usable bounds and correction effort |

Existing product decisions remain in force: best-effort suggestions, separate
Adil-out and bowling-wicket meanings, the scoped batter assumption, editable bounds
and durable corrections. The research process must not repeatedly ask for these
already resolved preferences. Compare time to first usable clip, accepted and missed
moments, incorrect attribution and boundary edits before optimizing model throughput.
The selected production approach remains open pending that evidence.

### Optional evidence paths

```mermaid
flowchart TD
    Source["Immich source identity and original bytes"] --> Cache["Shared evidence lookup and leased missing work"]
    Cache --> Select["Outcome-selected missing evidence stages"]
    Cache --> Evidence["Immutable evidence manifests and artifacts"]
    Select --> Decode["Oriented photo or timestamped video samples"]
    Select --> Escalate["Selected native faces, OCR, speech or VLM"]
    Decode --> Cheap["Objects, joints, edges, tracks and motion"]
    Decode --> Frames["Coverage frames and event keyframes"]
    Frames -->|If retrieval needs them| Encode["Versioned image and crop embeddings"]
    Frames --> Escalate
    Cheap --> Evidence
    Encode --> Evidence
    Escalate --> Evidence
    Evidence --> Bind["Shared occurrence binder and scene writer"]
    Edit["Identity, dates and user corrections"] --> Bind
    Bind --> PG["Canonical PostgreSQL OpenLABEL revisions"]
    PG --> Views["Verified SQL and Parquet projections"]
    Encode --> Vector["pgvector retrieval projection"]
    Views --> Apps["Life-stage stories, cricket and pet apps"]
    Vector --> Apps
    Apps --> Draft["Versioned what-if proposals"]
    Draft --> Bind
```

The boxes describe optional capability paths, not a compulsory sequence or new
independently deployed services. Reuse can bypass all inference; a selected temporal
model need not depend on pose, and a transcript/rule path need not run tracking.
Start with adapters around existing owners. Shared evidence scheduling needs one
claim authority; it must not turn the existing local SQLite ledger into a network
database. Apps may request missing evidence but cannot each launch an identical job.

### Established tools to evaluate and reuse

These are candidates with upstream implementations. Only existing Waffles receipts
establish prior local measurements. Pin package, weights/checksum, license, export,
input dimensions, precision and runtime; a model family name is not a reproducible
profile. CPU and GPU are placement candidates after method selection, with no
default preference independent of quality, cost, latency and shared demand.
Use an ablation to establish the marginal benefit of joints, edges, tracking,
embeddings or additional reasoning; plausible intermediate output alone is not
enough. A direct multimodal route can win if its complete outcome is better.

| Operation | Baseline or candidate | Reusable result and qualification |
| --- | --- | --- |
| Probe, decode and sample | Existing FFmpeg/ffprobe extraction | Oriented pixels, source PTS/time base, audio segments; measure decoding and transfer separately |
| Cut and frame selection | PySceneDetect AdaptiveDetector; OpenCV blur/change checks | Cuts and presentation frames with selection reasons; retain periodic coverage even without cuts |
| Objects and people | Existing Waffles YOLOv8n adapter; benchmark YOLO11n or another pinned nano model | Boxes/classes/scores; generic COCO objects do not prove cricket-bat, stump or tiny-ball recall |
| Human joints | YOLO11n-pose or MediaPipe Pose Landmarker Lite | Skeleton schema, joint confidence/visibility and transforms; compare children, helmets and crowded frames |
| Temporal association | ByteTrack; BoT-SORT when camera compensation or appearance helps | Clip-local tracks and uncertainty; named identity remains separate |
| Movement and edges | OpenCV sparse Lucas–Kanade flow, Sobel/Canny and contours | Motion/shape features; compensate camera motion and validate whether each feature improves selection |
| Named human identity | Existing native Immich face processing and reviewed associations | Reuse actual native face IDs; select sharp visible face crops before requesting missing recognition |
| Individual pet identity | Existing Waffles crop → CLIP → classifier; DINOv2-S or MegaDescriptor as comparisons | Reviewed reference-gallery matches, unknown rejection and calibration; dog detection is not Waffles recognition |
| Semantic image/text search | Existing compatible CLIP output; MobileCLIP or OpenCLIP candidates | Scene/crop vectors with exact embedding-space ID; benchmark local CPU cost and retrieval quality |
| Additional evidence | Existing timestamped speech; selected OCR and VLM calls | Cached evidence for unresolved actions/outcomes; avoid retranscribing existing compatible audio |

Sources for the candidate capabilities:
[YOLO11](https://docs.ultralytics.com/models/yolo11/),
[COCO vocabulary](https://docs.ultralytics.com/datasets/detect/coco/),
[MediaPipe Pose](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker),
[tracking](https://docs.ultralytics.com/modes/track/),
[ByteTrack](https://github.com/FoundationVision/ByteTrack),
[PySceneDetect](https://www.scenedetect.com/docs/latest/api/detectors.html),
[OpenCV flow](https://docs.opencv.org/4.x/d4/dee/tutorial_optical_flow.html),
[OpenCV edges](https://docs.opencv.org/4.x/da/d22/tutorial_py_canny.html),
[MobileCLIP](https://github.com/apple-aiml-research/ml-mobileclip),
[OpenCLIP](https://github.com/mlfoundations/open_clip),
[DINOv2](https://github.com/facebookresearch/dinov2/blob/main/MODEL_CARD.md),
[MegaDescriptor](https://wildlifedatasets.github.io/wildlife-tools/megadescriptor/).

Compare ONNX Runtime CPU as a portable export candidate, OpenVINO on compatible
devices, and validated CUDA/TensorRT or Apple acceleration where available.
Quantization and export require quality comparison. Bound both worker processes
and runtime threads: per-session defaults can consume the same physical cores
repeatedly. GPU placement includes transfer, warm-up and incumbent demand; busy
GPUs do not block independent CPU work.
[ONNX Runtime threading](https://onnxruntime.ai/docs/performance/tune-performance/threading.html)
and [OpenVINO export](https://docs.ultralytics.com/integrations/openvino/).

Online model-zoo weights can run locally. A hosted vision API is a separate optional
backend with explicit media-sharing scope, cost limits and cached responses; this
design does not enable automatic cloud upload or revive disabled pet fallbacks.

## Photos, video and the life-stage-action story

Use three meanings of structure explicitly: image edges are gradients/contours;
skeletal joints describe posture; graph edges are typed relations between
occurrences. None alone identifies a person, exact age or event outcome.

For a photo, retain the full scene and subject crops. Map face boxes and body
instances in the same oriented coordinate system; accept a face-to-body link only
when unambiguous. Joint angles, body orientation and object proximity can support
“holding a bat” or “kneeling beside a dog.” Proximity alone remains `near`, not
`holding` or `petting`. Occluded joints remain missing with confidence, not invented
coordinates. Human pose models are not pet skeleton models.

Preserve the existing [component and depiction contracts](photo-memory-ontology.md#identity-semantics-and-rendering).
An artifact or occurrence retains its parent asset, component/panel ID and polygon
where applicable, plus whether the subject is physically present or depicted on a
screen, printed photo or other carrier. Carry forward the reviewed, geometry-verified
`depicts` relation between carrier and depicted occurrence; overlap alone cannot
establish it. Keep actions attached to their actual participants: a person holding
a photograph does not make the face in it the actor doing the holding. A screen
participant can have their own visibly supported action without being physically
in the room. Scope associations, tracks and retrieval results to those contexts.

Keep capture/file date and place distinct from depicted/event date and place,
qualified by component or occurrence where supported. Preserve the existing
exclusion of collage originals from the growing-up chronology; their component
photos retain their own evidence and supported dates rather than inheriting the
collage file date. Unknown depicted dates remain unknown. Identity/date joins must
use the date of the depicted subject/event with its provenance, not automatically
the date the carrier was photographed. Preserve date precision and conflicts.
Join reviewed birth date/life-stage metadata only when that scoped date supports it.
Visual stage estimates are separate uncertain proposals; pose or body size cannot
establish age. A still can
support “Adil, in childhood, in a batting stance.” It cannot establish the motion
of a swing, a six, or progress in cricket skill. A story across dated occurrences
can describe participation over time without inventing a milestone or causal claim.

When the selected video route uses tracking, connect body detections within a shot;
joint changes and motion features can provide additional evidence where useful.
Reset or mark association ambiguous at cuts, crossings, long gaps
and occlusion. Clothing/appearance is bounded continuity evidence, not global person
recognition. Reuse a confirmed native face or reviewed subject association; seek a
few better face views when identity matters and remains unresolved. A helmeted
track can remain an unnamed actor or carry the separately labeled album assumption.

### Keyframes are reusable evidence

For a selected sparse-to-dense route, persist coverage and event selection separately.
Coverage samples span the entire
video, including quiet regions; candidates add pose transitions, motion peaks,
clear faces, object interactions, audio cues and aftermath. Dense decoding is then
bounded to candidate windows. Audit some rejected windows so the cheap gate's
misses are measured. A motion threshold alone would lose still photos, subtle
actions and silent wickets.

An event keyframe is a selected presentation frame, not necessarily a codec
I-frame. Record source fingerprint, PTS/time base and seconds, oriented dimensions,
crop/resize transform, selection algorithm/version, quality scores and reason.
Store exact selected frame bytes and the inputs underlying retained inference
results, together with verified byte hashes and extraction recipes. A recipe alone
does not satisfy durable evidence availability. Keep requested seek time separate
from observed decoded PTS; existing requested-time samples do not prove PTS fidelity.
Avoid assuming constant frame rate or using sample ordinal as source frame number.
Persist the selected frame set so different apps reuse it. A new selection recipe
can reuse existing samples and add missing frames without rerunning every stage.

Cricket can use selected capabilities for run-up, release, shot, running and aftermath
intervals; action/outcome rules combine temporal evidence, transcript and context.
Batting/bowling roles, person identity and four/six/dismissal claims remain separate.
Pet stories use detected animal crops, reviewed individual identity and surrounding
people/actions. Both preserve unknowns and user corrections. Best-effort suggestions
remain visible under their status; a confident prose sentence must not silently
upgrade the evidence behind it.

## Compute once: identity, cache and invalidation contract

Successful reusable pose/tracking results are durable observations with versioned
skeleton, coordinate, time and association semantics. The
[storage design](media-evidence-storage.md#logical-schemas-and-constraints) defines
typed query projections, retention roots and safe deletion. Store action labels and
intervals during enrichment: “all videos with bowling action” reads the action index
with zero decoding, vision inference or LLM calls, including query cache misses.
Missing/stale coverage remains explicit; search never silently starts enrichment.

“Once” means one reusable successful result per immutable input and computation
profile, with bounded retries. It does not promise exactly-once execution during
crashes or forbid explicit model upgrades. A uniqueness constraint plus leased jobs,
generation fencing and atomic publication prevents duplicate accepted results.

Proposed logical records below extend the existing PostgreSQL media boundary.
Names are design concepts, not claims that tables or endpoints already exist.

| Record | Required key and contents |
| --- | --- |
| Source version | Owner/access scope, original asset ID, content fingerprint, media metadata; separate capture/file and depicted/event date/place provenance |
| Artifact | Source version, parent/component/panel scope and polygon, frame PTS or still, crop/transform, byte hash, private URI, dependencies and extraction profile |
| Computation profile | Task, weights digest, preprocessing, runtime/export/precision, output schema and task-policy hash |
| Evidence result | Artifact/input manifest + profile digest, immutable payload/hash, confidence, completed/failed/pending/valid-negative state |
| Occurrence/relation | Stable scene occurrence, parent/component and physical/depicted scope, geometry/time, typed relations including reviewed geometry-verified `depicts`, evidence IDs; native face ID only when returned |
| Identity assertion | Occurrence → person/pet, method, scope, confidence, reference-gallery/rule revision and supersession |
| Embedding | Artifact or text revision, embedding-space ID, vector, checksum, source scope and generation |
| App interpretation | App/policy/prompt revision, dependency manifest, proposed claims/story, effective corrections and publication state |

Cache lookup includes owner scope, input byte hashes, crop, time interval, relevant
dependencies and full profile. Album membership, app name and a new run ID do not
invalidate generic extraction. The task-policy hash covers only that computation:
extraction profiles exclude app/story/identity rules. A pet classifier depends on
its gallery revision, but the underlying detector and crop encoder do not.
Different CPU/GPU numerical profiles are distinct
unless a reviewed compatibility policy explicitly permits reuse. Prompted VLM and
text embeddings also include the exact input text and prompt revision.
Pure pixel computations may reuse identical byte/profile results, but their bindings
retain component/depiction scope. Date/place, identity and app joins include the
relevant scope/relation revision in their dependency manifests. Correcting a depicted
date or carrier relation refreshes dependent stories/search without unnecessarily
re-encoding unchanged pixels or transferring a carrier's action to its depicted face.

| Change | Recompute | Reuse |
| --- | --- | --- |
| Person name, birth date, pet gallery or identity correction | Affected identity decisions, life-stage joins and narratives; text vectors only when rendered text changes | Source pixels, boxes, joints and compatible image/crop vectors |
| Cricket threshold, story style or what-if policy | App scoring/proposals and dependent text vectors | All compatible source observations and encodings |
| Encoder version | That embedding family and dependent rankings/classifiers | Decode, detections and other embedding families |
| Detector/crop or source bytes | Changed artifacts and their dependent features | Unaffected sources and separately keyed prior versions |
| ANN index configuration | Search index build/query profile | Stored vectors; no model encoding |

Retain successful stage outputs on partial failure. Distinguish “no animal” from
“detector never finished.” Store failure/backoff separately; no cache hit may count
as fresh inference. Persist artifacts before marking their manifest committed;
recover abandoned temporary objects. Track reverse dependencies for bounded refresh.
Retention protects referenced artifacts and corrections; deletion/access revocation
propagates to vectors, snapshots and app views, with private history handled under
the source retention policy. Do not deduplicate across owners by exposing cache hits.

## Database responsibilities and app experimentation

| Layer | Responsibility and boundary |
| --- | --- |
| Immich | Original assets, permissions and native faces/people; reuse supported reads/search, do not alter its private vector schema |
| PostgreSQL media schema | Canonical OpenLABEL revisions, assertions/corrections and shared evidence manifests; one shared writer reconciles contributions |
| Private file/object storage | Exact selected frames, crops, audio and reusable pose/track/raw payloads under immutable manifests, retention references and verified restore |
| Existing SQLite ledgers | Local operational progress and correction inputs until synchronized; preserve their writer ownership and durable edits |
| PostgreSQL pgvector schema | Proposed versioned retrieval projection over scene/crop/text embeddings; not another identity authority |
| Parquet + DuckDB | Versioned snapshots, grouping, analytics and repeatable offline what-if comparisons |
| Typed SQL projections | Action-code/video/interval retrieval and pose/track/time predicates; join current identities/corrections, preserve gaps and review/coverage state; rebuild without model calls |

Immich already provides contextual CLIP search and currently documents VectorChord.
Reuse supported search where it answers the query, while keeping our proposed
pgvector schema independent. Its model/vector data cannot be assumed compatible
with our crop, text or pose representations.
[Immich search](https://docs.immich.app/features/searching/).

An app resolves owner scope and current revision, requests evidence by source/profile,
and receives ready artifacts or a shared pending job. It never treats its own local
proposal cache as canonical. It can join person/date/life-stage SQL filters, relation
views, full-text speech/captions and vector candidates, then rerank with its own
action policy. Hydrate results from current verified facts and effective corrections.
Similarity scores are candidates, not confirmed identity or facts.

For “Adil playing cricket through childhood,” SQL resolves identity, permitted
assets and date ranges; vector/text retrieval broadens scene/action candidates;
relations restrict claims to the right subject; app rules group dated occurrences.
Changing “batting only” to “batting and bowling” reuses evidence. A what-if run pins
fact/evidence snapshots and saves its policy/results separately. Promotion writes
accepted interpretations through the existing correction/binder/writer path;
another producer's scene is preserved until explicit composition is implemented.
Rebuilding a search projection must never replay inference or erase corrections.

Historical what-if evaluation reads its pinned facts, while enforcing current
access and deletion rules; revoked data can make a historical run unavailable.
Live serving hydrates current effective facts instead. Promotion must rebase or
conflict-check against current source/fact/correction revisions, so a reproducible
old experiment cannot overwrite a newer correction.

## pgvector encoding and scaling path

Encoding, storage, index construction and query serving are four separate stages.
Plan them now, implement in bounded steps. First inspect the deployed Postgres and
extension versions, existing encoders, dimensions, supported exports and available
memory; the older infrastructure notes are not a live capability check.

Start with one justified image/text space plus the existing pet crop space where
compatible. An embedding-space ID includes model/checkpoint, modality alignment,
preprocessing, dimension, normalization and metric. Equal dimensions do not imply
compatible spaces. Keep face, pet, general image/text and optional pose embeddings
separate. Structured joints do not require an embedding until a useful query and
evaluation justify one. New text queries encode only the query; story edits do not
re-encode source images.

Budget cardinality as photos + selected video frames + selected crops + versioned
text, multiplied by retained encoder versions. Record actual vector/table/index
sizes, artifact storage, WAL, replica lag and backfill duration. Avoid embedding
every video frame by default. Backfill missing vectors in checkpointed batches,
with interactive queries and canonical publication protected by separate budgets.

Upstream pgvector supports exact search and HNSW/IVFFlat approximate indexes.
HNSW trades build cost and memory for search performance; IVFFlat needs representative
data before building. Tune `hnsw.ef_search` or `ivfflat.probes` against exact recall;
build settings include HNSW `m`/`ef_construction` and IVFFlat `lists`. Approximate
filtering can underfill results. Version 0.8.0+ offers bounded iterative scans;
selective filter indexes or partitioning are alternatives. Half-precision indexing
and quantized candidate retrieval with full-vector reranking are later options.
Keep metric/operator classes aligned. Rebuilding indexes does not require new
embeddings. These capabilities are upstream, not confirmed deployed here.
[pgvector](https://github.com/pgvector/pgvector).

Our rollout starts with exact retrieval and a frozen query set. Add ANN only after
measuring the need. Compare recall@k against exact neighbors and human relevance
separately: exact vector neighbors are not ground-truth identity. Include restrictive
owner/album/date filters, rare actions, unknown pets and recently corrected subjects.
No universal HNSW setting or row-count threshold is prescribed before measurement.

Measure p50/p95 query latency, underfilled top-k, index coverage/freshness, ingest
rate, RSS/I/O and peer budgets at projected corpus sizes and query concurrency.
Use query plans and `pg_stat_statements` where enabled; adding the latter can
require a server restart, so inventory it first.
[PostgreSQL statistics](https://www.postgresql.org/docs/current/pgstatstatements.html).
Index builds have their own CPU/memory/I/O allowance. Where appropriate, use
concurrent builds, inspect validity after failures and keep the prior serving
generation until validation completes.
[CREATE INDEX](https://www.postgresql.org/docs/current/sql-createindex.html).

Enforce access in the database/API before returning any candidate, with scoped
roles and tested row policies where used. Test under non-owner runtime roles:
table owners and bypass roles can evade normal row security. Recheck access and
source existence during hydration, including stale snapshot cases.
[Row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).

For an encoder upgrade, backfill a new space beside the old one, evaluate quality
and coverage, switch a versioned read alias, then retain the old generation for
rollback. Index-only tuning uses existing vectors. Deletions and revoked access
must apply to both generations during migration. A failed rollout restores the old
read profile without restoring stale facts over newer corrections.
