# Durable media evidence and query design

Date: 2026-11-28 (America/Los_Angeles). Status: proposed design and implementation
acceptance contract. No schema, storage service, extractor or capacity change is
implemented by this document. Applies to selected visual and audio evidence stages
across life-stage-action, cricket and pets; it does not require every workload to
run them. Timed occurrences, typed attributes and relations form the shared model.

[Shared architecture](shared-vision-evidence.md) ·
[Delivery gates](../plans/shared-vision-evidence.md#durable-storage-and-query-acceptance) ·
[Canonical media boundary](media-workload-contract.md)

## Outcomes and current gaps

Retain selected keyframes and reusable successful pose/tracking observations so
another application, corrected identity or revised action rule can reuse them.
Support finding evidence around a moment, examining a subject's trajectory and
testing new pose rules without decoding or pose-model inference. Ordinary action
retrieval reads materialized action records with no analysis or LLM call. Preserve exact inputs
for retained results, reviewed corrections and evaluation fixtures. Durable means
protected from cache eviction while retained under policy, not immune to deletion.

The inspected cricket implementation at draft PR
[#301](https://github.com/homeiac/home/pull/301), head
`d4e98561b0c58a001a5972aa545b24d6dd04f957`, stores base64 JPEGs in replaceable
per-asset preparation JSON. Its extraction cache separation is useful but does not
establish immutable artifact generations or shared query projections. Recorded seek
positions are not verified decoded PTS. Its native-face bridge also uploads archived
Immich frame assets, stores their native IDs and adds a JPEG provenance comment;
those uploaded bytes differ from the preview bytes. These are inspected source
behaviors, not a new deployment or storage-readiness claim.

## Reuse existing formats within one authority model

Keep PostgreSQL OpenLABEL revisions and the existing writer as annotation authority.
Private storage holds immutable producer payloads and media bytes; PostgreSQL
manifests identify and verify them. Typed SQL and columnar views are rebuildable
projections with explicit source revisions. They cannot independently correct an
identity, replace a scene or waive native publication/readback gates.

The reusable unit is an occurrence with a source-relative interval, participants,
typed attributes and evidence-backed relations. Visual motion, spoken utterances,
sound events and contextual technique judgments share those interfaces while
retaining their different evidence and uncertainty. A still occurrence has no
invented duration. Domain-specific projections below accelerate useful queries;
they do not require a new canonical table for each adjective or activity.

| Existing format or solution | Use in this design | Boundary |
| --- | --- | --- |
| [ASAM OpenLABEL 1.0.0](https://www.asam.net/standards/detail/openlabel/) | Existing scene/occurrence, geometry, temporal and relation interchange; map pose points and track observations through a versioned vocabulary and binder | Schema support alone does not validate our semantics, publication or native face completion |
| [COCO keypoint conventions](https://github.com/cocodataset/cocodataset.github.io/blob/master/dataset/keypoints-eval.htm) | Named skeleton mapping and visibility conversion for compatible human-pose adapters | A joint index or visibility flag is not a track identity, confidence score or universal pet skeleton |
| [PostgreSQL range types](https://www.postgresql.org/docs/16/rangetypes.html) and typed tables | Owner-scoped artifact lookup, source/track/time joins, correction hydration and selected geometric predicates | Physical indexes and partitions require workload measurements; JSONB alone is not the query plan |
| [Apache Arrow datasets](https://arrow.apache.org/docs/python/dataset.html) and [Parquet/DuckDB](https://duckdb.org/docs/stable/data/parquet/overview) | Explicit typed interchange and versioned columnar projections for long trajectories, bulk analysis and model adapters | Projection metadata pins source revisions, skeletons and access scope; files do not become a second annotation authority |
| [MMAction2 pose annotations](https://mmaction2.readthedocs.io/en/latest/user_guides/prepare_dataset.html#skeleton-based-action-recognition); [SLEAP analysis HDF5](https://io.sleap.ai/v0.9.6/formats/analysis_h5/) | Existing downstream tensor/analysis layouts to adapt when the selected tool needs them | Preserve axis order, missingness and person/track mapping; neither format replaces the shared manifest |
| [FiftyOne OpenLABEL import](https://docs.voxel51.com/user_guide/import_datasets.html#openlabel-video) | Optional inspection/import interoperability baseline | Test supported mappings and report losses; do not assume arbitrary extensions round-trip |
| [WebVTT](https://www.w3.org/TR/webvtt1/) and [pyannote Annotation/RTTM](https://pyannote.github.io/pyannote-core/_modules/pyannote/core/annotation.html) | Timed transcript/voice cues and overlapping speaker-turn interchange | Rounded export times and local speaker labels do not replace source clocks, channels, provenance or named identity |
| [openSMILE feature definitions](https://audeering.github.io/opensmile-python/) | Existing acoustic feature-set conventions when acoustic analysis is selected | Pin feature set/windowing; pitch/energy measurements do not establish perceived tone or internal emotion |
| [YAMNet/AudioSet sound events](https://www.tensorflow.org/hub/tutorials/yamnet) | Established candidate vocabulary/model for sound-event enrichment; [class map](https://raw.githubusercontent.com/tensorflow/models/master/research/audioset/yamnet/yamnet_class_map.csv) separates Cheering, Applause, Chatter and Crowd | Compare event/confusion and boundary quality on this library; no local model selection or throughput claim |

Sources and exact compatibility limits are recorded in
[the research notes](#research-and-format-references). Pin library/specification
versions in each adapter. There is no requirement to deploy these tools together.

## Durable artifacts and lifecycle

Persist the exact bytes of selected coverage/event frames and image inputs
underlying retained inference results. A recipe and hash are useful provenance but
are not available evidence bytes. Keep extraction recipes to extend coverage or
recover explicitly missing data; never report regeneration as a cache hit. Retain
successful reusable pose/track payloads, including negative results and coverage,
without tying their lifetime to one application's current highlights.

| Retention class | Contents | Eviction/deletion rule |
| --- | --- | --- |
| Temporary preparation | Decode scratch, incomplete writes, unselected candidates with no retained consumer | TTL/storage-budget cleanup after checking in-flight leases; never referenced by a committed result |
| Reusable evidence | Selected frames, successful pose/tracking results and exact inputs for retained results | Protect live references; unreferenced generations require an explicit retention/cost policy and grace period |
| Pinned evidence | Reviewed corrections/highlights, retained evaluation fixtures, native frame/face bindings | No ordinary cache eviction; source policy, access revocation and authorized deletion still apply |
| Presentation cache | Contact sheets, display thumbnails and other regenerable views | Independently evictable; original evidence references and native IDs survive |

Use private persistent file or object storage with atomic publish, verified hashes,
backup/restore and access checks. A new object-store product is not required.
Content addressing can deduplicate bytes within an owner scope; the same bytes can
have multiple source/time/component bindings. Do not use blob equality as occurrence
identity or expose another owner's data/cache existence. Keep original preview hash,
uploaded-JPEG hash and native Immich frame ID separate. Existing native frame/face
bindings are retention roots: deleting/recreating an upload is not a safe cache
refresh. Native tags and filenames are discovery aids, not the provenance authority.

Commit protocol: write a temporary object, verify bytes and profile, publish the
immutable object, then commit its manifest/dependencies through the owned writer.
Use uniqueness and generation fencing for retry races. A manifest is ready only
after referenced objects are available. Retain verified outputs on partial failure;
recover abandoned objects without making incomplete results discoverable as ready.

For file-backed storage, include initial directory creation in the durability
protocol: persist newly created directory entries in their parents before
acknowledging publication. Syncing entries inside a child does not by itself
establish that child's name in its parent. Exercise initialization and sync failures
as well as later object/manifest commit failures; state filesystem assumptions.
On retry, an existing ancestor may be the leftover result of a failed parent sync.
Re-establish the required ancestor durability through a declared trusted boundary;
directory existence alone does not settle interrupted initialization.
For other storage backends, verify the equivalent namespace/publication guarantee.

Garbage collection marks eligible unreferenced objects, observes a grace period,
then rechecks references and leases before deletion. Reference creation and deletion
must share a concurrency protocol so a collector cannot delete a newly pinned blob.
Track planned, tombstoned, deleted and failed cleanup states. Source deletion/access
revocation propagates to native derivatives, vectors, projections and caches under
the source policy. Check tombstones during backfill and projection rebuild to prevent
resurrection; enforce current access even for historical snapshots. Retained audit
metadata must follow that policy and must not leak deleted private content.

## Logical schemas and constraints

These are proposed logical relations, not existing migrations or a replacement
canonical store. IDs and foreign keys are owner-scoped. Source/profile/result
revisions are immutable; mutable lifecycle state and current projections are
separate. All query rows retain the exact evidence and scene revisions they project.

Verify what a provider's checksum actually hashes. A digest of a path or native
identifier proves reference identity, not a content version; even a cryptographic
algorithm name does not establish byte provenance. Record fingerprint kind and
scope explicitly. Keep exact retained-input hashes separate from current-original
content correspondence. A cached preview's hash can validate its historical bytes
while remaining stale relative to a same-path replacement. Require an authoritative
content-revision check or verified original-byte correspondence before asserting
current-source freshness. Unknown correspondence withholds dependent current claims,
not the immutable historical observations. Test same-path/different-content with an
unchanged native checksum and cached preview, including correction/query reuse.

| Relation | Core fields and semantics |
| --- | --- |
| `source_version` | `owner_id`, native `asset_id`, `version_id`, source content digest where verified, fingerprint kind, stream ID, media kind, access/deletion revision; a legacy stat fingerprint remains explicitly weaker evidence |
| `artifact` | `artifact_id`, source version, media role, private object URI, byte digest/length/type, dimensions, transform, extraction profile, parent/component geometry and physical/depicted scope |
| `frame_sample` | `sample_id`, artifact ID, stream, requested seek time, observed integer PTS, rational time base, decode ordinal, source-time mapping, selection profile/reasons/quality; still images use explicit still semantics |
| `audio_segment` / `clock_mapping` | Source stream/channels, exact retained input reference, original sample bounds/rate and/or PTS/time base, resampling/normalization profile, source-time offset/drift transform with uncertainty/version; processing sample indices never masquerade as original time |
| `speaker_track` / `transcript_span` | Recording/run-scoped speaker cluster and overlapping turns, transcript/word spans with ASR/alignment profile, language and correction state; named identity is a separate assertion |
| `voice_match_assertion` / identity mapping | Versioned evidence-backed relation between scoped speaker clusters, matching profile/score semantics, unknown/conflict/review state; separate optional reviewed person/native-ID binding and dependencies. No globally stable person identity is inferred from a local speaker label. |
| `evidence_result` | Input-manifest digest, computation profile/weights/runtime/schema digest, immutable payload reference/digest, result state, coverage, attempt provenance; distinguish successful negative, pending and failure |
| `skeleton_definition` | Version/digest, species/domain, joint names and order, edges, coordinate dimension/convention, units and visibility/confidence semantics |
| `attribute_definition` | Versioned vocabulary code, allowed target/participant roles, typed value schema and units/enum/reference frame, cardinality, temporal scope, measurement/interpretation/rubric semantics and validation rules |
| `attribute_assertion` | Target occurrence/participant and optional subinterval, definition version, typed value, source evidence/result and profile, confidence/calibration or unknown reason, review/publication state, dependency/correction/supersession revisions |
| `pose_sample` | Pose observation ID, result ID, sample ID, anonymous subject observation, skeleton ID, coordinate/transform reference, optional track membership with association provenance |
| `keypoint` | Pose ID plus joint code, nullable typed `x/y/z`, visibility state, confidence with its semantics and missing reason; no invented zero coordinates for missing joints |
| `track_segment` / `track_member` | Track ID scoped to source/stream/shot/tracker-result, observed intervals, sample/pose membership, association confidence and explicit gaps/cut boundaries; splits/merges/reruns retain lineage |
| `feature_interval` | Source/track, interval, feature/rule version, input evidence revisions, units, score, coverage and gap/interpolation policy; geometric candidates remain separate from accepted action assertions |
| `action_occurrence` / `action_participant` | Projection of stored scene action/occurrence ID and revision, source video, controlled action code and vocabulary version, observed interval, separate padded playback bounds, optional scoped participant, evidence references, classifier/rule profile, confidence and review/publication state |
| `delivery_link` / `cricket_action_detail` | Stable delivery/association ID with review state, bowling/batting action IDs with link provenance, action-boundary profile and optional phase anchors; batting direction code (`leg`, `off`, `straight`, `unknown`), batter handedness and field-reference evidence, direction method/confidence |
| `outcome_occurrence` / `action_outcome_link` | Outcome ID/code, observed time interval, linked delivery/action with attribution evidence, affected participant/roles, nullable runs and scoring scope, dismissal/catch details, confidence/review state, source/evidence/rule revisions; conflicting or unlinked outcomes remain explicit |
| `pattern_assertion` | Versioned technique/behavior concept linked to participant and action interval, supporting observation IDs, rule/classifier/rubric version, contextual inputs, confidence/abstention, review/correction revision; e.g. user's cricket “fishing” concept |
| `action_coverage` | Source version, action vocabulary/profile, examined intervals, coverage method, successful negative versus pending/failed/unprocessed state, source/evidence revision and index watermark; sampling coverage is not proof of action recall |
| `artifact_reference` / lifecycle | Artifact/result dependency edges, consumer revision, retention class, pin reason, lease/generation and lifecycle state; projections and backups have recorded generations/deletion handling |

The attribute contract supports numbers/quantities, enums, booleans, text and typed
references without turning all values into untyped strings. Enforce the definition's
value type, units, permitted targets and cardinality at publication, with exactly
one permitted value representation per assertion. Index frequently queried
definitions in typed projections; retain numeric feature sequences in typed payloads.
Examples include batting direction, technique flags, speaker turn and perceived
speech tone. Track evidence per attribute rather than assigning one confidence to
an entire heterogeneous action. Attributes can cover subintervals or several timed
values. Corrections append revisions without mutating original observations.

Native face/person IDs and reviewed identity assertions join through the existing
binder and relation model. A model's person-array position or local track number
cannot become a native identifier. Stable corrected occurrences remain separate
from model tracks. A new tracker generation or ambiguous split/merge requires an
explicit reviewed crosswalk before transferring an identity assertion.

Use opaque entity references independently of display names and aliases. Alias
assertions retain their target, source/reviewer, scope and revision; the same name
may belong to multiple entities. An explicit user assertion that two entities are
distinct constrains automatic matching until explicitly superseded, including when
their names coincide. Label changes must not merge their observations or strengthen
source-specific attribution quality. Preserve raw features and invalidate only
dependent identity/query projections; a nickname edit is not a new extraction input.

Correction dependencies include verified derivative lineage, not only an original
asset identifier. A copy/export mapping retains both source versions, correspondence
evidence, temporal/spatial transform and uncertainty. Carry rejection provenance
onto the supported overlapping unit/region/interval; apply a label or preservation
decision only when its original task/claim/context premises remain applicable.
Retain the originating correction revision and mapped scope; changed semantic
context remains unresolved pending reassessment. Drift, partial overlap
and adjacent unrelated material must remain explicit. Unverified lineage cannot
silently reinstate a rejected interpretation or justify whole-asset propagation.

Use native identifier types at integration boundaries, `bigint` for PTS/decode
ordinals, positive integer time-base numerator/denominator, nullable finite floating
coordinates and typed vocabulary/status keys. Interval projections use declared
integer tick ranges or a documented conservative conversion to source-time ranges.
Store model-specific optional fields in versioned payloads rather than untyped
strings used as hot query predicates. These are logical type requirements; physical
DDL, constraints and migrations must be tested before deployment.

Enforce compatible skeleton/coordinate profiles, finite numeric values, valid
dimensions, owner-safe references and completed-input dependencies. Confidence
range constraints come from the declared producer schema, not an assumed universal
0–1 scale. Preserve producer confidence separately from COCO visibility. Maintain
an explicit unknown/occluded/absent distinction where the producer supplies it;
do not manufacture a distinction it cannot observe.

For video, retain observed PTS and rational time base as source timing authority;
requested seek time and sample ordinal are separate. Account for stream origin,
rotation and display transforms. Repeated PTS need an additional decode/sample
identity. Declare half-open intervals `[start, end)` in the query projection and
explicitly convert OpenLABEL's interval representation at import/export boundaries.
Do not silently convert inclusive ends with `+1` unless the indexed unit and mapping
justify it. A track may contain multiple disjoint observed ranges. Sparse samples
do not prove continuous motion through unobserved gaps.

An extractor's selection policy must be tested at exact and just-after timestamp
boundaries. For an at-or-after policy, retain rational time arithmetic through the
conversion to decoder ticks and verify the observed filter time base; rounding a
requested offset must not select an earlier frame. Validate display transforms on
asymmetric image content so clockwise/counterclockwise mistakes cannot pass through
dimensions alone. Record actual output dimensions and fit rounding. Declare the
adapter's supported sample-aspect-ratio/display-matrix subset and explicitly reject
unsupported transforms rather than silently assigning them a familiar rotation.

2D pixels, normalized coordinates, relative depth and calibrated metric 3D are
different profiles. Keep projection/calibration provenance when available. Queries
compare compatible coordinates after recorded transforms; image-space “above”
depends on the orientation and y-axis convention. Photos support posture predicates,
not duration, velocity or temporal action claims.

## Query paths and physical layout selection

### Action search is a stored-data query

The primary user query is **all videos with bowling action**, then filters such as
**Adil bowling**, date/life stage or batting versus bowling. Persist action
occurrences during enrichment and project them through the shared writer's verified
generation. Query the controlled action code and effective state, group by original
source video, and return ordered matching intervals, playable bounds, confidence,
review status and evidence links. Multiple deliveries produce one video result with
multiple moments. A frame upload or overlapping analysis window is not another video.

Resolve known terms through a versioned vocabulary/alias mapping and structured
filters; a query-time LLM or semantic encoder is not a dependency. Retrieval must
perform zero decoding, pose/tracking inference, action inference or LLM calls,
including on cache miss. A missing index returns an explicit unavailable/incomplete
state. Unknown action terms do not silently trigger a new analysis job.

Participant identity is optional for the broad bowling query. The person-filtered
query joins current reviewed/scoped identity assertions; an unnamed bowler must not
disappear from the unfiltered results or be guessed to be Adil. State which review/
confidence policy is applied. Accepted/reviewed, predicted, rejected and withheld
states remain distinguishable; unverified local proposals cannot impersonate the
canonical published index. Preserve existing best-effort proposal visibility as a
separately labeled view under its current contract.

Report coverage with the frozen library/source scope and indexing watermark:
processed, valid-negative, partial, unprocessed, failed and stale sources. “All”
means all stored matches within that declared scope/policy, not an unmeasured claim
of perfect recall. Audit missed actions on held-out full recordings. A current
source revision without a matching index must appear in the coverage gap, not as
“no bowling.” Query workers never repair coverage by launching inference.

This prohibition covers analytical decoding/extraction and inference. Normal media
playback may read and decode the original or retained playable derivative after
retrieval; that does not reanalyze content or synthesize missing annotations.

Action classification and search are separate lifecycles. A new action-model or
rule version runs as an explicit enrichment/backfill over compatible retained pose,
track or frame evidence, with its own evaluation, resource budget and revisions.
It does not rerun unchanged upstream extraction/pose work. If evidence is inadequate,
record the missing dependency and plan bounded new work; do not claim that arbitrary
new action concepts can be inferred from any existing skeleton. Projection rebuilds
reuse stored action results and require zero model calls. Queries serve a verified
generation while a replacement is built, with current corrections/access checks.

Corrections must affect query membership as well as displayed fields. A correction
overlay, synchronously updated effective projection or explicit stale/unavailable
response must prevent a corrected action/direction/person from remaining in the old
filter or being omitted from the new one. Hydrating already-selected rows alone
cannot recover records excluded by stale index predicates.

Field values, whole-event acceptance and support for individual claims are separate.
An actor, participant, outcome or observed-time correction must revalidate dependent
relationships without erasing explicit reviewed values. Current native assignments,
evidence readiness/deletion and policy versions may change independently of the
application correction revision. Query and publication contracts must bind these
dependencies and define their scoped freshness/recheck guarantees; a historical
readback receipt is not current support. When an authority is unavailable, withhold
only dependent support and retain independently valid reviewed assertions. A display
name edit is distinct from person reassignment. Specify consistency points rather
than claiming a simultaneous snapshot across unrelated stores.

Derive coverage from the current authorized source/event scope independently of
an old projection. Newly added sources, manual events and corrected entries must
not disappear from missing/stale accounting merely because they were never indexed.
Never expose unauthorized counts. These are implementation acceptance obligations;
provider bindings, physical representation and concurrency tests remain required.

### Bowling, batting and linked outcomes

Persist explicit source-relative start/end times for each bowling and batting
occurrence. A versioned boundary profile defines what those times mean: for example,
run-up through follow-through for bowling, or shot preparation through completion
for batting. Optional release/contact/phase anchors refine the interval where
supported. Store observed bounds, boundary uncertainty/completeness and independently
configurable playback padding; truncated/occluded starts remain uncertain. Do not
claim precise delivery boundaries from the enclosing analysis window alone.

Outcomes are linked evidence-backed occurrences with their own bounds, since runs,
catches and dismissal evidence can occur after the action. The delivery/action link
needs temporal and participant evidence; nearest time, a shared broad window or a
first same-role actor cannot establish attribution. Preserve ambiguous/unlinked
results rather than transferring one delivery's outcome to the next. A correction
may split/merge deliveries while retaining prior IDs/revisions and reviewed links.

| Stored field | Meaning and query behavior |
| --- | --- |
| Bowling/batting observed interval | Source-relative start/end with profile, evidence and boundary confidence; query returns times directly |
| Batting direction | Leg side, off side, straight or unknown relative to the batter/field; retain handedness, field/camera orientation and trajectory evidence where used |
| Runs | Nullable count with declared scoring scope (batter runs, extras or team total), evidence and status; unknown is not zero and those scopes are not interchangeable |
| Dismissal | Dismissed participant, method when known, evidence and review state; an appeal, attempted run-out or spoken intention is not a confirmed out |
| Catch | Catch occurrence, fielder/ball/participant links where known and success/uncertainty; connect to a dismissal only when supported |
| Bowler credit | Separate attributed outcome from batter dismissal; retain existing distinction between Adil-out and bowling-wicket, including no automatic bowler credit for run-outs |
| Outcome/playback interval | Outcome's observed span and a derived playable interval covering supported action/aftermath, without stretching the claimed action duration |

Left/right in the image does not define leg/off side. Handedness and camera/field
orientation can change, and a bat pose alone may not establish ball direction.
Keep missing direction unknown with its reason. A corrected handedness/orientation
can refresh dependent direction interpretations from sufficient retained evidence;
it must not relabel unrelated actions or require unchanged pose inference.

Queries include all bowling videos with delivery bounds and known outcomes, Adil
bowling with a supported wicket, batting to leg/off side, and off-side shots with
known batter runs. Return distinct source videos with matching moments; expose
unknown/conflicting direction or outcomes under the declared filter policy. A
filtered “known runs >= 4” result does not imply excluded unknowns scored fewer runs.
No such query computes new boundaries, direction, action or outcome labels, or calls
an LLM. Persisted observed evidence and versioned interpretations must be present
before these filters are advertised as available.

These are cricket vocabulary/projection extensions of shared life-stage-action
occurrences, not a separate canonical cricket database. They require the existing
schema/vocabulary/binder/readback process. Geometric candidates and uncertain
outcomes cannot bypass actor grounding or native face-completion gates.

### Audio and attributes over time

Audio occurrences need source-relative start/end, sound/utterance type, transcript
and speaker turn where supported. Retain exact audio input bytes for retained model
results, source sample clock/channels and processing transforms alongside immutable
transcript, acoustic-feature and diarization outputs. Reuse compatible existing
audio results; a new tone or story policy must not automatically retranscribe them.
Word timings, utterance boundaries and diarization turns may differ and need their
own profiles and uncertainty. Preserve overlapping speech and gaps.

Use the attribute registry for acoustic measurements such as pitch, energy and
speaking rate with units, measurement window and calibration/normalization profile.
For example, digital full-scale energy is not calibrated sound-pressure level.
Perceived tone such as excited, hesitant or sarcastic is a separate versioned
interpretation with rubric/model, confidence and abstention; loudness alone cannot
establish it or the speaker's internal emotional state. Tone may change within an
utterance. Unknown tone is not neutral tone. Local diarization labels identify
segments/clusters, not named people; reviewed/validated identity binding remains
separate. A crowd shout does not become the visible player's speech by proximity.

Make sections/utterances independently addressable with their own content/category
attributes and speaker references. A user-facing anonymous voice reference must
resolve to a recording/run-scoped cluster; repeated labels such as `speaker_0`
across recordings do not establish the same voice. Within-recording diarization,
cross-recording voice matching and human-confirmed person mapping are three distinct
claims. Preserve overlapping speakers, unmatched clusters and conflicting matches.
Cross-recording matches carry their evidence/profile and uncertainty; a later person
mapping does not rewrite the immutable diarization output or fabricate a native ID.
Corrections to a cluster split/merge, match or person mapping append revisions and
recompute only dependent attributes/projections. Applications can query sections
by anonymous voice reference or current confirmed person mapping, with the same
access, correction and freshness rules as visual tracks and face bindings.
These are proposed logical contracts, not implemented or evaluated voice recognition.

Reviewed person mappings are not the only permitted attribution route. Under an
authorized identity policy, a clear self-introduction can seed an automatic named
voice assertion with exact source span, speaker-cluster binding, recognized name,
method and uncertainty. It remains distinct from a verified native person binding
and subsequent voice-match evidence. Preserve self-introduction versus third-party
introduction/mention/quotation and ambiguous recognition as separate cases; do not
transfer a name to another voice by proximity. Human confirmation/correction can
revise the assertion but is not a compulsory naming step when the content supports
attribution. Existing native-ID publication authority remains unchanged.

Video and audio clocks require a declared mapping with offset, drift and uncertainty
when needed, including edited clips, resampling, VAD-removed silence and channel
changes. Unsupported synchronization cannot prove which delivery a reaction
describes. Store attributed event relations separately from speaker identity and
lexical claims: the speaker saying “six” is not necessarily the batter, and the word
is not proof of six runs.

Timed-text and diarization formats are interchange/export adapters, while the
manifest retains exact source clocks, schema and provenance. WebVTT millisecond
cues and the inspected pyannote RTTM writer's three-decimal start/duration and
fixed channel field cannot retain every source timing/channel detail. Validate
each used adapter's precision, overlap and loss policy; never recover exact sample/
PTS timing from a rounded subtitle by assumption.

“Highlights with lots of cheering” requires stored sound-event intervals
independently of transcript or speaker tone; cheering can overlap intelligible
speech. Link cheering to the highlight's event or
declared aftermath window; unrelated cheering elsewhere in the same video is
insufficient. Persist the cheering class/profile/confidence, observed intervals,
deduplicated cheering duration, coverage fraction and applicable normalized
intensity summary. A versioned rubric maps “lots” to declared thresholds/aggregation
and comparison scope. Class confidence is not intensity, duration or crowd size;
window-to-interval formation and aggregation have separate versioned rules.
Relative microphone gain, distance, clipping or soundtrack
can invalidate raw-loudness comparisons; preserve uncertainty and counterexamples
for loud music, commentary, applause-only and unrelated later cheering.

The query joins stored highlight/cheering records, returns original videos with
matching moments and evidence, and deduplicates overlapping sound windows. Search
uses the named rubric or an explicit threshold over retained summaries; it performs
no new waveform processing or labeling. Missing audio, valid silence, unanalyzed
audio and failed processing remain distinct. A semantic cheer label cannot itself
prove a run, wicket or particular player's involvement.

Other queries such as speech with a stored excited-tone label during an event use
typed attribute/interval joins and explicit event linkage. Return segment bounds,
actor/speaker uncertainty, evidence and review state with zero query-time ASR,
audio-feature extraction, tone/sound classification, diarization or LLM calls.
Missing attributes or coverage remain gaps; new attribute definitions need explicit
enrichment/review before being advertised as searchable.

### Technique patterns and same-delivery queries

The user's “fishing” concept means reaching to play a ball that, under the declared
coaching rubric, should have been left. Represent it as a versioned technique
assertion on a batting occurrence. Retain observable cues separately: reach relative
to stance/body, balance, bat path, and ball line/trajectory relative to the batter
or crease where visible. The “should leave” judgment depends on the rubric and
available context; a reach or off-side shot alone does not prove it. Declare
required evidence, thresholds, counterexamples and abstention for incomplete views.
Do not mandate ball tracking or an LLM for every source; research the smallest
sufficient evidence path and retain reviewed manual labels as valid inputs.

Materialize technique assertions during explicit enrichment or review. “Show Adil
fishing” reads the stored concept code/aliases, current participant binding and
action bounds. “Adil went fishing and got out” additionally joins a supported
dismissal outcome on the same delivery, with Adil as the dismissed batter. A video
containing an unrelated wicket, an appeal, Adil taking a catch or another batter's
dismissal must not match. Require scoped delivery/participant links, not just common
video membership or temporal proximity. The result describes linked events; it
does not infer that fishing caused the dismissal.

Return the batting interval, technique evidence, dismissal interval/method when
known, playback bounds, confidence and review state. Missing outcome linkage stays
unknown. User corrections can accept/reject the technique, change the actor or
repair the delivery association without rewriting raw pose/track evidence. A new
rubric creates a new interpretation version and an explicit evaluation/backfill
over compatible evidence; query execution never starts that work. Coverage is
tracked for the technique profile as well as broad batting/bowling labels. Querying
an unindexed technique reports a gap rather than synthesizing a label with an LLM.

### Pose queries and measured physical layout

Start with typed projections for the declared queries and immutable payload access.
Do not prescribe one indexed PostgreSQL row for every joint of every decoded frame.
Compare normalized keypoint rows for selected samples with typed per-pose arrays
and columnar sequence projections when data volume warrants it. Keep joint names,
schema and missingness explicit in either layout. Select a layout on measured
ingest/write amplification, storage, query latency, bytes scanned and rebuild cost.

Candidate indexes include owner/source/profile plus observed sample time for bounded
frame reads; owner/track/time for trajectories; and B-tree filters with GiST range
indexes for interval overlap. Action retrieval adds owner/action-code/effective-state
and source-video keys, with participant/date filters where measured. A PTS range must use one declared stream time base;
cross-stream queries require the recorded source-time mapping. Index only measured
predicates. Partitioning, compression, chunk size and caching are tunable profiles,
not reasons to re-extract observations. Avoid a file per joint or tiny frame parquet.

| Representative query | Execution and correctness contract |
| --- | --- |
| All videos with bowling action | Stored action-code lookup, declared state policy, distinct original videos with all matching playable moments and coverage summary; no inference/LLM dependency |
| Adil bowling, or batting versus bowling | Current scoped identity plus action filters; return stored action bounds and independently linked known outcomes; no new recognition |
| Batting to leg/off side, with known runs or dismissal | Stored direction/outcome fields joined to the same supported delivery; unknowns/conflicts explicit, observed bounds separate from playback, no query-time analysis |
| Adil fishing, including fishing and getting out | Stored versioned technique plus current actor and same-delivery dismissed-batter join; unrelated wickets and unsupported causal claims excluded; no query-time classification |
| Speech with a given tone around an action | Stored timed attributes plus validated source-clock/event mapping; overlapping/unknown speakers and tone changes preserved; no query-time ASR/diarization/tone inference |
| Highlights with lots of cheering | Stored cheer intervals and versioned duration/coverage/intensity rubric joined to the correct moment; deduplicated sources/windows and no query-time audio analysis |
| Frames around a reviewed event | Resolve current permitted source/occurrence; range lookup; fetch exact referenced bytes with requested/observed time distinction |
| Visible wrist/shoulder trajectory for one track | Fetch compatible pose samples and named joints ordered by observed time; return confidence and gaps, not invented continuity |
| Wrist above shoulder over a duration | Versioned coordinate-aware predicate, declared minimum coverage and maximum gap; store a candidate interval and supporting samples, not a bowling fact |
| Same person's stance candidates across years | Current reviewed identity and component/event date joins followed by compatible pose predicates; keep unknown identity/date and model uncertainty visible |
| New cricket versus family-story rule | Reuse immutable inputs, recalculate only dependent features/interpretations, preserve original model subjects and effective corrections |

Declare query latency/freshness and storage budgets before measuring. Benchmark
representative short/long clips, multiple subjects, sparse/dense samples, model
generations and owner/date filter selectivity alongside ingestion. Record query
plans and actual row/byte counts. A successful toy query is not scaling evidence.
Exact SQL/geometry queries are the baseline; pgvector is optional for validated
pose/motion similarity encodings with an explicit embedding space and metric.

Arrow/Parquet projections carry schema versions, joint/axis definitions, source and
scene revision manifests, transforms, access/deletion generation and checksums.
Keep raw timestamps and nulls during export. Build new snapshots from retained
evidence, validate, then switch reader generations; never rerun inference to rebuild
an index or repair a projection. Restore/rebuild tests must preserve current
corrections and exclude deleted evidence.

## Interoperability, observability and planning acceptance

Adapters must round-trip supported joints, source time, coordinates, visibility,
track membership and unknowns against frozen fixtures. Test reordered joints,
missing/extra joints, multiple people, human/pet skeletons and unsupported 3D fields.
Reject or report lossy conversion explicitly. Tensor adapters declare axis order,
sampling/resampling and padding masks; the tensor's person dimension is not an
identity assertion. Do not load untrusted pickle artifacts as an interchange path.

Include source read, decode, selection, pose/tracking, persist/manifest commit,
projection and query stages in correlated OTel traces as applicable. Measure storage
by retention class, bytes/source minute, write/read amplification, cache hits versus
new work, reference/orphan counts, deletion backlog, freshness and query latency.
Label composite tool spans by the operations they actually include. A decoder
subprocess may also select, transform and encode; a subsequent validation span is
not a measurement of that tool's internal selection cost. Use additional profiling
only when needed to distinguish those costs before attributing a bottleneck.
Correlate CPU/IO/memory and co-tenant evidence before attributing bottlenecks. Include
bounded writer concurrency, batches, chunk sizes, queue/backpressure and drain/
rollback controls in the implementation. Apply current shared-budget admission and
highest-safe-ceiling/repeat rules before live tuning; the design grants no capacity.

Research and implementation plans must list evidence persistence, query semantics,
retention/deletion and observability as explicit steps of each selected stage,
with owner, dependencies and acceptance evidence. Discovery of an extraction/model
method alone is incomplete. The observed cricket plan found sparse sampling and
cache reuse but did not yet define this lifecycle/query design. That is a planning
coverage gap, not proof that its researcher never considered frame extraction.

The independent challenger accepted reuse of current authority boundaries and
requested query-led physical selection, gap-aware temporal semantics, bounded
retention and source-deletion tests. This design adopts those constraints. Exact
bytes for retained evidence replace recipe-only retention; recipes remain a recovery
aid. Actual layout/capacity selection remains open pending measurements.

## Research and format references

An outcome researcher compared the primary sources linked above; a separate
challenger independently considered OpenLABEL plus typed SQL, dense columnar
projections and selective retention. The selected design reuses existing authority
and format boundaries; physical layout and throughput remain unmeasured.

OpenLABEL is the pinned repository interchange contract. Its named point geometry,
frame intervals and relations require our declared skeleton/coordinate vocabulary;
its schema alone does not establish pose-query correctness. COCO supplies ordered
human keypoints and ground-truth visibility conventions, not temporal identity or
retention semantics. MMAction2's skeleton input separates coordinates from scores
in person/time/joint axes; adapters must carry source time and masks alongside it.
SLEAP carries node names, occupancy and scores with declared axis conventions, and
its [untracked-instance handling](https://io.sleap.ai/latest/reference/sleap_io/io/analysis_h5/)
does not establish persistent identity from an array slot.

PostgreSQL range indexes support interval predicates; they do not determine our
time mapping or workload SLO. [JSONB guidance](https://www.postgresql.org/docs/16/datatype-json.html)
also supports keeping frequently queried keys typed rather than relying on large
mutable documents. Arrow schemas and Parquet projections support bulk consumers;
use tested adapters and immutable snapshot manifests. None of these upstream
capabilities is a benchmark result for this media library.
