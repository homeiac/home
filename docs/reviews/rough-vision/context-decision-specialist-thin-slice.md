# Context, decisions and specific details

The next database-backed design is documented separately in
[Video enrichment: target design](../../architecture/video-enrichment-target.md),
with its target ER model and complete C4 diagram set. That document describes
intended changes; this review retains the finite implementation's history.

The finite successor adds three explicit operations around the saved general
description: gather existing information, decide which supported details fill a
known gap, and retain compatible specialist observations alongside the general
result. It reuses four previously published examples and their 56 video/chunk
sets. It makes no model, pose, face or transcription calls and does not scale the
general workload or modify the cricket campaign's workers.

The decision policy is deliberately bounded. The general-v1 schema excludes
cricket-specific roles. Exact-source independently reviewed cricket evidence
establishes a relevant domain; compatible registered role observations can fill
that schema gap at their own timestamps. Other sources keep their general
descriptions with no specialist selected. This is not a general semantic router
that discovers every possible specialist or executes arbitrary model text.

Generic results remain independently saved and queryable. A separate evaluation
result records context authority, policy and source hashes, per-scope decisions,
withheld reasons and additive specialist observations. Saved pose observations
are not automatically MMAction2 action labels. The graph shows explicit pose,
tracking, clip and temporal-action stages, with reused or unavailable status.

The new run re-inventories the context supplied to the earlier generic request;
it does not claim that request consumed newly extracted information. Actual OTel
operations link to the original generic trace. No new inference spans are invented
for reused stages. Publication has exact immutable ACK replay and fresh native
source/readback checks. Committed save state is reported separately from the
immutable precommit projection.

Status describes the operation, not the age of its inputs. **Verify source match**
is **verified** after comparing the recorded source version and evidence binding
with the current index. **Read saved frame data** is **completed**: the finite run
read its existing frame records, not newly decoded video pixels. Existing poses,
tracks and descriptions remain **reused**. Display/query overrides correct old
receipts without changing their immutable bytes. Changed sources stay withheld.

The executive and detailed dashboards have a separate four-example row, with
six cards, two backend charts, a plain-English pipeline and an execution
waterfall. Counts come from the existing PostgreSQL evaluation index and
current-source checks. A separate read-only timer refreshes these metrics;
processing services are not restarted. A closed test has zero ongoing rate and
no production drain estimate. Node status expires when the observer is stale.

Private evidence is retained in the implementation checkout under
`.local/stage-successor`, including prospective owner/reviewer registration,
scope-bound framework reuse assessment, focused rejection tests, prior failed
attempts, immutable four-source runs, query receipts and trace readbacks.
The original four-video review remains separate from this successor review.

General production scaling, independent clip recovery, meaningful grouping of
flash/cut fragments, capacity and reboot qualification remain outside this
finite implementation. Candidate roles and self-scores are not calibrated
accuracy or canonical person/action truth.
