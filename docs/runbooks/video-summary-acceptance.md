# Enriched video summary acceptance

Complete means the lookup returns all saved, source-matched evidence from the
authorities below. An empty result is valid when the authority has no record.
An unavailable source must be reported as unavailable. The reader must never
extract media, call a model, enqueue work, or change saved results.

Run from the repository root with the existing Piglet connection.

```sh
python3 scripts/photos/rough-vision/accept-video-summary.py --cases PRIVATE_CASES.json
```

The command runs the actual `video-summary --json` lookup by filename and asset
ID, then checks it against separate PostgreSQL and Immich reads. It exits
nonzero when a section is missing, a record differs, or an authority cannot
be read. Output contains counts and failed checks. It leaves the private
narratives, transcripts, names and coordinates out of its report.
`passed` is the reader verdict. `indexing_passed` and each case's
`upstream_misses` report the separate indexing check.

## Required results

### Best-effort summaries and remaining backfill work

Known people must be named in the saved consolidated narrative and slideshow,
even when individually attributed actions are missing. Reuse verified named
actions from both whole-video and exact linked chunk results. A generic whole-video
description such as “two people” must not hide named face/action evidence already
present in those results. Preserve the original anonymous wording as evidence,
not as the primary story when named evidence is available. Presence in a video
does not establish that people share a frame or that either performed an unbound
action. Show missing individual action links separately.

The API serves saved publications; the existing Kubernetes publisher composes
these summaries once per exact input revision. This is a presentation/publication
repair, not new inference. Regression tests must cover three or more people,
actions available only in chunks, different actors across camera cuts, and a known
person whose action cannot be bound. A names footer alone does not pass.

This includes references inside actions, not just their leading subject: “Name00:
standing beside the other person” is a service composition gap when the same two
uniquely named bodies are verified in every cited action frame. The diagnosis API
must flag `summary_companion_identity` until the saved narrative names that
companion. Preserve the original action and the companion's exact evidence links.
If multiple companions are possible, evidence is missing, or people occur in
different shots, report `companion_identity_unverified`; do not choose another
name from video membership. Participant-role backfill must resolve those cases.

| Observed gap | Responsible repair and acceptance |
| --- | --- |
| Named faces or bound chunk actions exist, but the displayed summary is generic | Service/publication repair: preserve names and every usable bound action in the saved narrative and actual HTML. Do not rerun face/action inference. |
| Native face rectangle crosses an image edge, with the correct saved image extent | Renderer repair: clip the visible rectangle, retain original coordinates in authoritative evidence, and keep its exact face/person/sample IDs. Reject mismatched image sizes, non-finite/reversed boxes and boxes wholly outside the image. |
| Legacy frame metadata omits geometry that an exact source-bound receipt retains | Reader repair: recover only missing fields using matching asset/version/binding/sample/hash/timestamp receipts. Never guess dimensions or overwrite conflicts. |
| Face detection/recognition has missing current sample receipts | Face backfill: finish only missing current-source samples, retain terminal processing receipts, and distinguish complete processing from successful naming. |
| A current named face and anonymous action exist, but no unambiguous actor relation is saved | Actor/action backfill: persist the native face/person-to-body/track relation and the exact supported action interval, evidence samples, confidence and withholding reason. Do not assign a group action to everyone present or propagate identity through ambiguous tracks. |
| Saved action text has no typed OpenLABEL action/participant relation | Action publication backfill: use the existing ontology and stable vocabulary IDs, actor/object roles, interval and source/revision links; verify typed readback. Free-text display is best effort and does not certify OpenLABEL publication. |
| Life stage, pose coverage or speaker attribution is absent | Inspect the corresponding producer receipt first. Record missing, pending, failed or withheld separately. Reuse retained frames/poses/transcripts; backfill only the absent stage. Do not infer life stage or a speaker from a named face. |
| An Immich person assignment conflicts with independently supported life stage and age at capture | Identity-consistency validation is an open gap in the video-summary service. Join the exact face/person occurrence, saved visual-stage evidence, confirmed birth date/year and supported capture/event date; preserve provenance and uncertainty. Flag an incompatible assignment for review, without automatically choosing another person. Distinguish an incorrect upstream assignment from a service that faithfully copies it but omits the consistency check. |
| A repaired source input exists but its saved consolidated revision is stale | Run the existing optimistic, INSERT-only publication refresh; publish a new exact-input revision before serving it. No composition or producer work during a read. |

**Open OpenLABEL publication gap (observed December 7, 2026).** The saved-video
query can return a named person, an explicit individually linked action and
complete face-backfill receipts while still reporting `missing_openlabel_mapping`.
These are usable best-effort slideshow inputs, not complete typed action enrichment.
Face completion and a successful slideshow export must not clear this gap.

The participant/action publication backfill owns the repair. First check whether
an exact source-bound typed relation already exists: reuse and link it if present,
and classify an omitted existing relation as a service/publication problem. If it
is absent, reuse the saved actor/action evidence to persist the existing ontology's
stable action code, actor and supported recipient/object roles, interval, and exact
source and revision links. Do not infer an individual action from co-presence,
assign a recipient without evidence, or invent a code for unsupported prose;
retain explicit unknown/withheld reasons instead. Missing typed publication alone
is not a reason to rerun face detection or media inference.

Find candidates through the natural-language query endpoint (for example, “List
video backfill gaps for missing OpenLABEL mappings, with counts and pagination”).
The deterministic video-action query uses `view=gaps`, `gap=missing_openlabel_mapping`,
`coverage=any` and `face_backfill=any`; results link to original videos. Querying
only reports potential work and never dispatches a backfill. Acceptance requires
source-current typed round-trip readback for every required participant, preserved
named prose and face boxes, and the gap remaining visible until the mapping is
actually verified. Keep example assets, names and collection counts in private
API receipts rather than this document.

**Latest slideshow review (December 7, 2026).** API export and browser checks
verified original-video playback, both requested face labels in every selected
clip, saved action display, and visible face-processing status. A reviewed clip
still had no individually linked actions despite complete face processing; retain
that actor/action gap explicitly. The selected clips had no saved transcript
segments, so transcript pass-through checks did not establish transcription
coverage. Trace the audio producer receipt before classifying that absence.

The review also exposed older generic companion wording alongside a corrected
named version of the same action. This remains a service/publication defect:
when exact actor, action and evidence links establish equivalence, prefer the
verified companion-resolved form in the primary narrative and preserve the older
wording only as provenance. Do not collapse distinct intervals or unsupported
relations. Add a regression covering generic and corrected variants arriving
from whole-video and linked chunk results; validate the persisted narrative and
the actual HTML after refresh. Existing playback/name-presence checks alone do
not establish that this defect is fixed. Neither successful export nor complete
face processing clears this defect, missing actor links, identity-consistency
uncertainty or the OpenLABEL gap above. Private verification receipts retain the
specific examples; no producer backfill is dispatched by this review.

**Open identity/life-stage gap (observed December 7, 2026).** A reviewed video
passed face processing for 34/34 retained frames, while its 80 prepared body
observations contained zero known life stages. The owner identified an incorrect
Immich person assignment that the API and slideshow faithfully reproduced. The
diagnoser's `native_person_assignment` pass established assignment presence, not
identity correctness; `life_stage_producer_unverified` remained unknown. Zero
known stages in the packet does not establish whether the producer failed, never
ran, withheld a result, or produced evidence that was not linked.

Backfill acceptance must trace the life-stage producer receipt and reuse existing
evidence before scheduling missing work. Connect the existing
[age/stage compatibility check](../../scripts/knowledge-index/memory-acceptance/caption_participants.py)
and [capture-date age context](../../scripts/knowledge-index/cricket/age_context.py)
through source-bound video occurrences, preserving birth-year age ranges, date
conflicts and separate visual-stage uncertainty. An age derived from the assigned
person's birthday is not independent evidence that the assignment is correct.
Report assignment presence, identity consistency and producer completion
separately. Missing evidence must be unknown; a supported mismatch must be an
identity-consistency conflict, never a successful identity validation. A conflict
does not identify the replacement person. Verify compatible, incompatible,
missing/withheld-stage and uncertain-date cases, plus owner corrections surviving
republication. Refresh affected saved summaries and highlights after a verified
correction. This contract is required work, not a claim of deployed validation.

Face-backfill completion is not life-stage/action completion. The diagnosis API
and slideshow must expose that distinction. Keep per-video gaps and native IDs in
private API/operator reports rather than committed fixtures. Backfill acceptance
requires round-trip actor/action roles and source bindings, not merely a positive
job completion count.

This extends the existing [coverage findings](../reviews/video-evidence-coverage-research.md)
and [video backfill dashboard](video-backfill-dashboard.md), using the
[OpenLABEL participant contract](../plans/photo-memory-ontology-design.md) and
[life-stage/action scaling gates](../plans/life-stage-action-scaling.md).

The same lookup must return one `consolidated_summary` with separate location,
faces, actions, and pose tracking sections. Each section reports availability
and points to the saved evidence in the same response.

**Indexing miss.** Rough indexing is expected to pass existing source-bound
Wikimedia GPS context to the indexer and preserve the cache key and candidates
in saved evidence. A lookup-time cache hit can recover the information for the
reader. It does not count as evidence that indexing received it. When the cache
record predates the publication and the saved input has no matching reference,
the executable reports an upstream miss separately from reader completeness.

| Section | Pass condition |
| --- | --- |
| Whole video | The exact asset, current source hash and binding, latest committed run, publication receipt, and original result match PostgreSQL. A lookup by UUID and filename returns the same record for the requested asset. |
| Clips | Each committed child appears once with its exact bounds, description, activities, actor and face evidence, and publication receipt. Clip membership matches the selected summary revision. The original result preserves failed or withheld child statuses when present. |
| Native frames and observations | `native_frames` and `native_observations` contain every row from the current native index for the asset, including timestamps, geometry, landmarks and tracks where saved. The verified preparation packet and its sampled pose evidence are separate. |
| Location, people and OCR | The original Immich asset provides recorded coordinates and place names. The lookup returns exact indexed keyframe and native face records, current identity references, and all readable original and keyframe OCR regions and visible Immich faces. Names are backed by Immich person and face IDs. A named face alone establishes no body-track or speaker identity. |
| Saved Immich and GPS enrichment | Preserve capture metadata, owner-scoped tags, and saved OCR for the exact original and retained keyframe assets. Return source-bound GPS enrichment inherited from previous results and any existing Wikimedia nearby-place cache entry for the recorded coordinates. Keep nearby candidates separate from the recorded location. Make no new Wikimedia call. |
| Transcript and prior context | Preserve all saved transcript segments with timestamps, text, and association information, plus linked prior captions, frames, tracks, face candidates and specialist context. Distinguish saved audio from a track association. |
| Actions and specialist detail | Return each current, source-matched action and specialist record alongside the generic result. Keep original evidence, review annotations and confidence fields available. |
| Coverage and origin | The catalog identifies completed library, GPS and identity publications. Return the saved results, receipts and linked contexts from matching backfill publications. A missing asset has no synthetic result. Include explicit availability for the Immich read, GPS cache and preparation packet. |

The private case file is a JSON array. Each entry contains `filename`, `asset`
and an optional `expect` object. Use `expect.profiles` for the expected completed
profile prefixes. To keep positive and negative cases in the sample, use
`expect.present` or `expect.absent` with any of `location`, `transcript`, `ocr`,
`named_people`, `native_actions`, `specialist`, or `wikimedia`. The executable checks exact
records independently of these coverage expectations. Cases and raw evidence
belong in a private directory.

Use a named-person case from each face-link path, a location-and-transcript
case, a completed identity-backfill case, and a case with missing optional
data. Include a case with nonempty specialist evidence when certifying that
path. Results apply to the cases exercised.
# Saved photo action query acceptance

The additive `photo_actions` search provider must compile natural language into
a typed registered plan and replay it without model calls. Matches require an
explicit saved action-to-face occurrence link and a current named native face;
mere co-presence, descriptions, unmatched targets and stale geometry cannot count.
Every participant in a multi-target action must pass its native binding check.

Return distinct-photo counts for visible imported scope, faces, named faces,
individually linked actions, their named intersection and complete face/action
coverage. Return a bounded ordered page and snapshot/plan-bound cursor. Backfill
candidate queries return overlapping reason counts and paginated photo evidence;
they never enqueue work or turn absent evidence into negative action labels.

Source cutoff and imported scope must be visible. The checkpoint comes from the
existing corrected photo reader projection, not a new inference pass. Live names,
visibility, reference versions and face boxes are read from native Immich in the
same transaction as counts and selection. The isolated derived schema is updated
only by the reviewed importer; service credentials remain SELECT-only. Promotion
uses compare-and-swap and immutable content digests. Serving stays on Kubernetes,
with its existing requests and VPA. Verify both live queries and a second page
after the image digest PR reaches Flux.

## Saved video face/action query acceptance

`video_actions` is a separate deterministic provider under `/v1/search` and
`/v1/query`. It queries committed, source-matched video results and saved
identity-resolved actor actions; the photo reader projection is not reused for
videos. Natural language compiles to `view`, `coverage`, `gap`, and
`face_backfill` parameters. Counts are distinct videos, never frame photos.

Search answers which original videos have saved names and individually linked
actions. It must use the saved per-video/person coverage and published actor-action
links, without expanding or joining retained frame rows on each request. Each
qualifying action has an explicit actor UUID, nonempty saved identity evidence,
and a supported link method covering its cited frames. Named companions must
also be present in saved person coverage. Scene-only captions never qualify.
Detailed face-coordinate and frame-witness diagnosis remains separate from this
discovery query. Source bindings and current Immich labels are checked at read
time; identity/action evidence is the disclosed saved checkpoint, not a fresh
recognition pass. Original saved action text and its saved name remain
distinguishable from the current label. Results link to the original videos.

Return counts for indexed videos, faces, named faces, explicit individual
actions, their intersection, all named people covered, face-backfill processing
status, matching videos, and overlapping gap reasons. Return only the requested
keyset page. Cursor reuse must bind to the query plan and composer contract. Video paging is live keyset paging: counts can change as retained evidence is updated, while UUID ordering prevents duplicate page entries.
Every result must expose `face_backfill.status` as complete, incomplete or unknown;
completion does not guarantee correct names or exhaustive action coverage.

Potential backfill gaps include absent summaries, absent retained faces, unnamed
faces, missing individual actions, unresolved saved identity links, incomplete
face processing and missing OpenLABEL mappings. Saved actor prose is useful
best-effort evidence, but it does not establish a canonical OpenLABEL action or
recipient relation. A future participant/action backfill must persist those
mappings; the query service must not fabricate them or enqueue work during reads.

API-only acceptance uses `verify_photo_action_queries.py --media videos`: compile
both matching and gap queries, replay the registered definitions without model
calls, compare counts, and verify a second disjoint page. The default invocation
continues to exercise the independent photo provider.

The standalone Kubernetes `video-action-index` worker incrementally projects saved
frame, face and actor-action receipts into typed query facts. It composes with the
publisher and never invokes it. Optimistic receipt/observation comparisons guard
updates. Per-video/person coverage is published atomically and exposed with
`evidence_as_of`. `query_index_pending` is a **service index freshness gap**, not
missing ingestion: partial refreshes and checkpoints older than ten minutes
withhold matching results and report unknown face processing. Counts remain
explicitly snapshot counts with `counts_complete=false` during lag. The worker
limits each changed-row batch to 4,096 rows, each statement to 15 seconds, and
uses no parallel database workers. A database advisory lock and CronJob Forbid
prevent overlapping refreshes. Requests, VPA and database-only networking remain
configured. No media cache is created.
