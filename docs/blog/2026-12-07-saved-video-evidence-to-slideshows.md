# From Saved Video Evidence to a Playable Slideshow

The request sounded small: find a few videos with named people and saved individual actions, then turn them into a slideshow with face boxes. The index already held descriptions, faces, poses and processing receipts. The useful result should have been a small page of original-video links followed by a playable HTML export.

Instead, discovery initially did too much work. It expanded frame evidence to answer a question about videos. The background query index also timed out intermittently. Meanwhile, a successful face backfill could coexist with missing action mappings, and a correctly drawn name could still come from an incorrect upstream identity assignment.

We ended with separate APIs for discovery, diagnosis and export, plus explicit gaps for the work that remains. The path there exposed several distinctions that an enriched-media service needs to preserve.

## Ask the index a video-sized question

Finding videos with named actors does not require returning every frame that supports those identities. The search response needs a video ID, its original Immich link, the saved named actions, coverage status and a cursor. Detailed frame geometry becomes relevant when diagnosing a particular claim or drawing the slideshow.

The saved-video query now reads derived per-video/person coverage and saved published actor-action links. It checks the current source revision and reads current person labels separately. PostgreSQL computes counts and applies the page boundary; the client receives only the requested page rather than downloading the collection to choose three items.

Pagination limits the result transfer, not all database work. Counts still require examining the eligible population, and pages follow a live keyset rather than a frozen snapshot. The response exposes its snapshot and evidence age so callers can recognize changes between requests. The [video query implementation](https://github.com/homeiac/home/blob/master/scripts/photos/video-summary-service/video_summary_service/video_actions.py) makes those limits part of the response contract.

Natural language is a front end to this deterministic query. A first request can invoke the compiler to register a supported definition. Replaying its query ID, revision and parameters executes the registered query without another model call or a backfill dispatch. Unsupported predicates must remain explicit; the compiler cannot quietly drop a condition to produce a plausible result.

One cache bug made that distinction concrete. We upgraded the saved-video query profile, but an existing natural-language request could still retrieve its older compiled definition. Execution then rejected the obsolete profile. The registry cache now incorporates the provider profiles, and a regression test checks that a profile change recompiles the request while ordinary replay remains deterministic. [Registry fix](https://github.com/homeiac/home/pull/571)

## Keep discovery, selection and rendering separate

The slideshow workflow composes existing endpoints:

| Operation | Responsibility |
| --- | --- |
| Natural-language search and deterministic replay | Find videos with saved individually linked actions; return counts, pages and potential backfill gaps |
| People lookup | Resolve exact current labels to person IDs, preserving ambiguity |
| People-filtered catalog | Select a bounded page containing the requested identities and check saved-summary, geometry and export eligibility |
| Highlight export | Read the selected original videos and saved evidence, then return portable HTML |

For a collection with at least two named people, the client passed two resolved identities to the catalog and asked for three eligible videos. This uses the people-selection API; it does not imply that the saved-action provider supports an arbitrary minimum-person predicate. The catalog can return a clip whose faces are usable but whose individual actions are absent. That gap has to survive into the output.

The [thin client](https://github.com/homeiac/home/blob/master/scripts/photos/video-summary-service/people-highlight) passes IDs and cursors between these operations. It does not rank candidates, infer actions or render the page locally. A separate exporter lets another client reuse the same selection without duplicating the rendering logic.

The HTML plays original video and draws saved face and pose observations in browser JavaScript. Observations expire after a short interval; a gap in saved evidence hides the overlay. The player does not invent continuous tracking between samples. Export runs on the existing Kubernetes service, checks source media, enforces media budgets and removes server temporary files when it finishes.

## A background index still needs a cheap read path

Moving expensive joins out of the request path helped, but the projection worker still had to stay current. Its writes use the previous receipt and observation values as an optimistic compare-and-swap. A changed source cannot silently overwrite a newer projected value. This follows the ownership discipline described in [the earlier Daft and PostgreSQL queue post](2026-12-04-daft-postgres-video-queue-locking.md), applied here to derived query facts.

The worker bounds changed-row batches and statement durations, prevents overlapping refreshes and publishes coverage with a checkpoint. Partial work or a checkpoint older than ten minutes becomes `query_index_pending`. The API treats that as service index lag, not evidence that ingestion never produced the faces or actions. It withholds matching results when the checkpoint is stale instead of presenting old coverage as current.

The first performance correction removed redundant frame-table joins from coverage refreshes. Completion comes from saved processing receipts, while retained sample totals already exist in the video catalog. Recounting and revalidating every retained frame was unnecessary for this discovery contract.

Receipt comparison was a second problem. The native receipt table had a covering index, but the derived side still fetched wide table rows to compare receipt headers. We added corresponding covering indexes to the derived frame and face facts. The new indexes were valid, yet the expected improvement did not immediately follow.

The missing piece was visibility. PostgreSQL reported zero all-visible pages on the initially loaded derived tables. An index-only scan still needs to establish whether a row is visible to its transaction; without the corresponding visibility-map bit, it visits the heap. Including the requested columns in an index makes an index-only scan possible, but does not guarantee that it avoids heap access. [PostgreSQL index-only scan documentation](https://www.postgresql.org/docs/16/indexes-index-only-scans.html)

We added `VACUUM ANALYZE` for the derived fact tables to the existing post-install provisioner. After that maintenance, the plans selected index-only scans for both derived receipt comparisons. Two consecutive scheduled refreshes completed successfully. The index and maintenance changes are recorded in [PR #573](https://github.com/homeiac/home/pull/573) and [PR #574](https://github.com/homeiac/home/pull/574).

Those were live checks, not a sustained-load benchmark. An earlier warm match replay took about 0.88 seconds; final acceptance requests took roughly three to four seconds, and a later search reported about 7.19 seconds of query execution. Consistent subsecond latency remains unfinished work. The important operational improvement was a usable request path with visible freshness and bounded background work, rather than an unsupported latency promise.

Immich and Valkey recovery was also happening during this work, handled separately. We did not establish that the query changes caused those incidents, and a successful query refresh was not evidence that the wider recovery was complete.

## “Complete” needs an object

Face processing, identity correctness, action attribution and ontology publication answer different questions:

| Evidence returned | What it establishes | What remains separate |
| --- | --- | --- |
| Complete face-processing receipts | The required detection and recognition processing finished | Whether an assigned identity is correct |
| A named face box | A saved face occurrence has a person assignment and usable geometry | Whether that person performed a scene-level action |
| An explicit saved actor-action link | The saved action is attributed to that actor with supporting links | A canonical OpenLABEL action and participant relation |
| A playable slideshow | Media playback and presentation work for the selected evidence | Completeness of enrichment or correctness of every semantic claim |

The final three-clip export illustrated this directly. All three reported complete face processing and displayed both requested names. Two had saved individual actions. The third had names and face boxes but no individually linked action, so the page showed that gap instead of assigning the scene description to both people.

Missing OpenLABEL publication is another distinct case. Useful named action prose can exist without a verified stable action code, actor/object roles and interval. The [backfill acceptance document](../runbooks/video-summary-acceptance.md#best-effort-summaries-and-remaining-backfill-work) now assigns that repair explicitly: first look for an existing source-bound typed relation and link it if present. If the relation is absent, reuse the retained evidence to publish the supported mapping. Ambiguous recipients and unsupported actions retain unknown or withheld states.

A missing mapping does not automatically justify rerunning face detection or media inference. Conversely, if the typed relation already exists and the service omits it, that is a reader or publication bug. The potential-work query reports candidates and counts; it never starts the backfill itself.

## Test the artifact the user actually sees

A JSON response containing names is insufficient evidence that the browser drew them. The export check played every selected original, sought through saved samples, inspected the canvas's actual label draws and checked the visible narrative against the saved named actions. It also exercised tracking controls, sparse-observation gaps, mobile layout and transcript pass-through.

All three originals decoded and played, and both requested names were drawn in every clip. The browser made no external requests while playing the portable export. Transcript pass-through checks succeeded, but the selected clips had no saved transcript segments; this run did not demonstrate spoken-word transcription.

The service regression suite passed 215 tests, including query paging, source matching, partial-index handling and receipt-index access paths. Browser checks establish presentation behavior, not identity correctness or full semantic quality. Those still need their own evidence and backfill acceptance criteria.

Changes went through reviewed PRs. Reader updates used pinned images and Flux; database indexes and maintenance used the merged-source operator through Kubernetes. Resource requests and VPA configuration remained explicit. The final deliverable was a small portable slideshow backed by saved evidence, with the missing work still visible beside the moments it could already show.
