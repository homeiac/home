# Life-stage/action science journal

## Question: what happened when CPU inference was added?

The existing **four Mac Metal and three RTX lanes stayed running**. CPU trials used frozen evaluation faces. They did not claim new library jobs, and their answers do not count as production completions.

The table below projects the same **24,305 pending/running face jobs**, observed at **2026-11-27T23:40:05-08:00**, at each recorded baseline and during-trial production rate. This fixes the amount of work rather than confusing elapsed progress with a speed improvement. Withheld cases are outside that queue. These are historical diagnostic projections, not a live ETA or causal speedup estimate.

| Added Mac CPU | GPU production faces/min before → during | Projected remaining time before → during | Projected minutes saved | Shared completion objective |
|---|---:|---:|---:|---|
| Mac +10 CPU threads · joint | 25.99 → 26.58 | 15h 35m → 15h 14m | +21 | HOLD |
| Mac +6 CPU threads · joint | 25.99 → 27.39 | 15h 35m → 14h 48m | +48 | HOLD |
| Mac +7 CPU threads · two calls | 31.18 → 29.38 | 13h 00m → 13h 47m | -48 | HOLD |

The positive projections do **not** establish useful CPU production gain. GPU workload mix and controls varied, no new CPU production faces were published, and independent annotation publication/readback counts are unknown. The six-thread arm passed the measured workload budgets but had incomplete quality coverage. The ten-thread and seven-thread arms breached workload latency budgets. Keep the existing GPU allocation and CPU production lanes zero.

## Where was the bottleneck?

| Added Mac CPU | CPU requests measured | CPU model time processing prompt | CPU model time generating answer | Mac GPU faces/min before → during | RTX GPU faces/min before → during |
|---|---:|---:|---:|---:|---:|
| Mac +10 CPU threads · joint | 5 | 84.2% | 15.8% | 7.40 → 6.20 | 18.59 → 20.39 |
| Mac +6 CPU threads · joint | 4 | 86.4% | 13.6% | 7.40 → 6.40 | 18.59 → 20.99 |
| Mac +7 CPU threads · two calls | 4 | 91.0% | 9.0% | 7.99 → 6.59 | 23.18 → 22.78 |

**Measured slow stage inside the added CPU model: prompt processing.** Runner prompt timers account for 84–91% of its measured prompt-plus-generation time. This does not isolate the image encoder. These fractions cover all completed evaluation requests in each arm, including drain; their denominator differs from the fixed production-rate windows.

**Observed production symptom: Mac Metal throughput fell. Hardware cause: not established.** The saved GPU windows do not contain matched per-stage/device attribution sufficient to separate CPU contention, memory bandwidth, image processing or another cause. A no-CPU control also fell from 156 to 139 production checkpoints per five minutes. Neither utilization nor throughput alone proves a causal resource bottleneck.

## Query the evidence directly

[Existing timing evidence JSON](../../../scripts/knowledge-index/library-server-timing.json) contains `cpu_backfill_comparisons`. Each row has:

- `completion_objective`: fixed remaining work, original time bounds, production counts and backend breakdowns; CPU replays separate; unmeasured verified publication fields explicitly null.
- `completion_assessment`: the shared engine's exact decision, reasons, diagnostic rates, finish-time projection and objective fingerprint.
- `cpu_timing`: raw aggregate prompt/generation seconds, request denominator, scope and receipt reference; unknown causal attribution explicit.

[Runnable DuckDB query](../../../scripts/knowledge-index/cpu-backfill-comparison.sql) recomputes production rates and projected time from those counts and bounds, and returns measured slow stage, per-backend changes, unknown cause and the recorded shared completion verdict. It was checked against the engine's projection for all three trials.

From the repository root, with the existing Python DuckDB environment:

```sh
python3 - <<'PYQUERY'
from pathlib import Path
import duckdb
query = Path('scripts/knowledge-index/cpu-backfill-comparison.sql').read_text()
duckdb.sql(query).show(max_width=300)
PYQUERY
```

The computation is `remaining / (unique production count / window seconds)`, holding remaining work fixed. Positive `projected_minutes_saved` means a shorter projection. It is not proof of quality, publication or causation.

## Deterministic decision and provenance

The shared `completion_objective.project` engine produces the stored projection and HOLD reasons. Its source SHA-256 is bound in each row; its objective SHA-256 must match before the dashboard renders. Missing independent production readback and missing new CPU production contribution cause HOLD. The seven-thread trial additionally has no projected finish-time reduction. The existing qualification path still applies reviewed quality, workload/service budgets, original controls, repeats and ownership; the completion helper never admits a trial by itself.

This reporting change adds no second promotion gate or canonical annotation store. Native face IDs, the existing queue and OpenLABEL publication/readback architecture remain in place. No new inference was run. Full raw receipts and the remaining-queue snapshot stay in private local evidence; only aggregate observations are committed.

## Grafana

- [Throughput and projected remaining backfill time](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=299)
- [Measured CPU stage and unresolved hardware cause](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=300)
- [Selected production allocation](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=298)

## Verification

The direct DuckDB query agrees with the shared projection engine for all three recorded arms. The generated dashboard and metrics suite passed all 44 checks. Flux applied report revision `008f5ad`; independent Grafana-served API readback returned version 89 and verified panels 299–300, including HOLD, the 84.2% stage fraction and explicit unresolved hardware causation. The source helper SHA matches every recorded assessment. No live CPU inference or admission was performed.

The self-contained shared projection helper is pinned to [commit 3143ecb in PR #295](https://github.com/homeiac/home/pull/295). All three photo objectives were replayed through its committed CLI and independently checked against the DuckDB query; decisions, reasons and projections are unchanged. Each evidence row records the updated full source SHA-256 and revision. The helper is offline and does not admit or execute a trial. Broader qualification/native-accounting integration is a separate follow-up and is not claimed complete here.

The generic offline implementation is now committed in [PR #296](https://github.com/homeiac/home/pull/296) (`7627b49`, neutral observers/safety) and [PR #297](https://github.com/homeiac/home/pull/297) (`fd953d0`, native accounting and completion gate), stacked on helper [PR #295](https://github.com/homeiac/home/pull/295) (`3143ecb`). Independent review of the affected native/capacity/adapter paths passed 65 focused tests before the final commits. The coordinating chat reports 318 integrated tests plus 43 subtests, and exact replay of the three photo objectives. These are code and offline-replay results: the decision remains `not_admitted`, `proceed=false`. The media accounting bridge and ordered execution gates remain pending. No live CPU trial or deployment is implied.
# Enrichment reader integration: November 28, 2026

### Root cause verified against the original implementation

Revision `43e0d7862617b020fc1e1ed7748c6df36fd13198` predates the library
linking changes. In `library_backfill.py:249` the producer inserts one job per
native face. `library_worker.py:46` asks about that marked person alone. Its
action schema accepts a verb and caption text; `infer` saves the verb, code and
text and returns complete for a known stage and nonempty action (lines 256–282).
The current job supplies the actor ID. No output field or completion condition
requires an ID for another participant or an additional predicate in the text.
The original `library_review.py:84` creates exactly one actor role for the
leading verb and appends the caption suffix as text. On the reused-parts path
it also replaces every dictionary placeholder with the current subject.
`album_cards.js:139` skips phrase attachment for individual descriptions.
`photo-stage-metrics.py:29` counts job statuses; it cannot detect either gap.

Offline replay of that revision over the current saved checkpoint reproduced a
three-face group card with three primary actor links. The third actor's caption
suffix referenced two other people, with zero participant IDs attached. A
mocked model response containing a second participant and a secondary action
also produced a complete job with no participant field. Replaying the original
six-example selection on the current checkpoint yielded six available primary
actor links in the enriched card projection. This replay does not reconstruct
historical browser state. The original example script selected photo, date,
name and outcome, omitting the face ID; the supplied original-photo URLs did
not deliver the enriched card. Native subject linking, counterpart coverage
and delivery through the user-facing link are distinct checks.

The inference queue being drained did not prove delivery of face/action tags. The
library reader tagged only the leading verb, skipped participant processing for
individual observations, mapped every reused placeholder to the main actor, and
had no per-photo route. Links previously supplied opened the Immich original rather
than this reader. This is a delivery defect, not missing inference.

The integration now projects native face IDs, current person labels and actor-bound
action spans from saved results. Generic participant replacements require separate
caption/checksum/native-geometry-bound decisions; model agreement is labeled local
two-label-order evidence, not human truth. A referenced companion is attached only
to its preceding predicate, so standing beside someone does not make them a
participant in a later object-holding action. Reused descriptive/copula captions
retain their saved subject and expose sitting/looking controls without new age or
primary-action inference. Names refresh independently of descriptions every five
minutes; stale identity inventories fail closed after fifteen minutes.

The owner-scoped inventory contained 71,225 photos and 82,808 visible native face
detections. The full actor-link projection audit found no dangling face/actor IDs or
duplicate action occurrences. One audit after reused-caption support produced
86,947 action spans before the final conservative modifier guard; this is a count of selectable spans, not photos, model calls,
semantic-quality confirmations or canonical publications. The unverified secondary
participant candidate count initially reported 16,366 observations. That included
2,839 generic subjects already replaced by reused native placeholders; the corrected
count is 13,527 before applying the separately saved participant decisions. The
final audit consumes those decisions too. The resolver's candidate scope is 6,869
photos, a different denominator. Progress in the private reader distinguishes it
from completed primary inference (76,644 complete, 4,600 reused, 1,255 withheld).

At audit timestamp `1795937905.8891919`, after applying saved secondary decisions,
the reader projected 86,943 action spans and 13,507 still-unresolved participant
observations across the same 71,225 photos/82,808 native faces. The live pass was
still running, so the secondary counts are timestamped observations, not a final
resolution claim. Raw cached subjects are no longer counted as missing companions.

Validation: 27 focused tests plus 13 subtests passed; JavaScript syntax and scoped
Ruff checks passed. Five served examples passed authentication/no-store, exact asset
selection, real thumbnail decode and current native-box correspondence. Actual
Chrome checks clicked all 28 face/action controls across named, unnamed, multi-person,
reused and reviewed examples, comparing highlighted native IDs to the control's
declared actors/participants. The native-face deep link selected its intended face.
This checks delivery mechanics; it does not claim every saved caption is correct.

The reader has a hashed private release and rollback. The extra participant pass
uses one existing Mac context serially, resumes after reboot, preserves source
results and withholds failed unchanged inputs instead of repeatedly retrying them.
The queue was still running at this checkpoint. No original media, Immich caption,
canonical PostgreSQL schema, model serving capacity or main worker lane policy was
changed. Reader/queue aggregate telemetry is exported through the existing library
metrics service; private metadata and account usage readings stay local.

Reproduce without inference:

```sh
python3 scripts/knowledge-index/memory-acceptance/audit_library_links.py PRIVATE_ROOT --cards
python3 -m pytest scripts/knowledge-index/memory-acceptance/test_library_links.py scripts/knowledge-index/memory-acceptance/test_library_worker.py scripts/knowledge-index/memory-acceptance/test_caption_participants.py -q
```

### Whole-photo actions and group activity, November 29

The group worker processes the full photograph with native face boxes, requests
every detected subject in bounded batches, and checks a second label order.
The reader renders the shared actors and recipients as well as each person's
actions. Existing reviewed action spans contribute when their face IDs and
geometry still match. The second real photo demonstrated why this matters:
the model agreed on two simple predicates, while its saved review also
contained two verified interactions. Reading the saved review restored those
roles without another inference request.

Two served three-person photos passed the private browser check. In one,
three individual standing buttons and one group standing button highlighted
the expected faces. In the other, five individual action buttons and five
group action buttons matched the saved actors and recipients. Both included
a clickable name for every native detection. Run
`verify_group_activity.py ROOT --asset UUID` to repeat the check against the
served page and its saved source evidence. The five-person applause example
is a synthetic interaction test. These checks cover two real photos and do
not measure semantic recall across the library.

The browser initially found three renderings of one reviewed sentence on the
same card and two copies in its face-selection feedback. The group summary,
person observation and original claim all reused the same saved spans. The
reader now presents the reviewed sentence once, preserves its links, and shows
a separate group line when it conveys shared activity or spatial context.

A second photo exposed a different error. Expanding a plural mention after
“next to” assigned immediate adjacency to both other people in a row. For a
clearly aligned, closely spaced row the projected caption uses native face
geometry to identify direct neighbours. A three-person standing or sitting
group can describe the middle person between their two neighbours. Wider rows
can list people in image order. Ambiguous rows receive no inferred order. Tests
cover mirroring, renaming, four faces, overlap, spacing and multiple rows.
Two served browser checks passed, including clicked face boxes for the middle
and both neighbours, and a single visible copy of the reviewed interaction.
No inference calls were needed for this change.

### Full library group-action rollout, November 29

The owner-scoped source snapshot contained 71,225 photos. Of 31,385 with a
native face detection, 31,378 entered the queue. Seven known composites or
depictions were excluded. Multi-person work takes priority over single-person
work. The old per-face queue had no pending or running jobs. The existing
participant worker retained one Mac lane; group work used up to three Metal and
three RTX lanes. This allocation is a rollout setting, with no speed-optimum
claim. The ongoing worker yields to primary jobs and fresh peer activity.

Run `group_queue.py ROOT --status` for the mutable queue counts. A saved result
with no agreed actions is withheld. A saved photo with at least one agreed
action can still contain individual faces with unknown actions. Existing valid
results are reused separately from new saves. First-wave reader verification
covered both backends. Two two-person after-cards each had two individual action
buttons and one collective button; all six clicks matched their native face IDs.
One early RTX answer failed verb-format validation. The worker now sends an
explicit RTX JSON schema; its two independent observation passes and semantic
validator still apply. Permanent invalid results remain queryable.

Grafana's existing Knowledge Index panels 273 and 274 consume the new
`library-group-actions` stage. A Prometheus readback confirmed both backend
series after the reporter adopted the common metric types and help strings.

Read-only saved action examples, from `scripts/knowledge-index/memory-acceptance`:

```sh
python3 find_photo_actions.py --people 1 --person Nikhil --stage school_age --action smiling --limit 1
python3 find_photo_actions.py --people 2 --person Asha --shared --action smiling --limit 1
```

Here people means current native face occurrences. The first command checks
saved per-face evidence against current geometry. The second checks completed
whole-photo observations against the current source checksum and all native
boxes, then requires the same predicate and target set across all faces.
Both produced matching live reader links without inference. Group coverage
grows as the backfill commits.

### Deterministic library age enrichment, November 29

The inference checkpoint contained visual age categories. Its two manually
corrected face outcomes covered one photo. The worker's ordinary inference
result had no join to a birth year or capture-date authority. The correction
now runs during every native identity refresh. It writes one effective age
record per current native face, including a face without a settled inference
job. The review page and saved-action query consume this same published table.

Use the shared-workload playbook at master b649fbe7. The outcome researcher
found the catalog extraction can prefer Takeout and Immich can fall back to
file dates. Independent challenge found three owner-disputed dates, six known
composites, an exact age attached to one reviewed subject, and 878 current
detections without a usable saved job. The selected metadata path checks the
original camera DateTimeOriginal against the source Takeout timestamp, accepts
owner-confirmed capture facts, and retains disputed dates as vetoes. A depicted
face requires component evidence. Owner birth-year assertions and Immich birth
records resolve by current native group ID. Conflicting birth records withhold
the category. A same-age review is scoped to the specific photo and current
pair. A visual estimate remains labeled as such for a person without a birth
year. An age calculated from a year means the age reached in that calendar year.

The collector publishes private capture evidence with source versions. The
five-minute identity process builds face assignments and age tags in the same
temporary SQLite database and publishes them by atomic rename. Each tag retains
the visual stage, effective category, provenance and conflict reasons. The
enrichment checkpoint preserves the original model outputs for replay. An hourly
metadata refresh picks up new or changed sources. No model calls or inference
worker reallocations are part of this stage.

From the repository root, run the following for current counts or add
`--person` and an exact Immich display name for an individual.

```sh
python3 scripts/knowledge-index/memory-acceptance/report_age_tags.py
```

The underlying query counts unique face IDs. For photo counts use
`count(DISTINCT f.photo)`. Within each refreshed private
`reader-identity.sqlite3` snapshot:

```sql
SELECT previous_stage, stage, status, flagged, count(*) AS faces
FROM face_age_tags
GROUP BY previous_stage, stage, status, flagged;

SELECT count(*) AS changed_faces, count(DISTINCT f.photo) AS affected_photos
FROM face_age_tags AS a
JOIN faces AS f ON f.face = a.face
WHERE a.previous_stage IS NOT a.stage;
```

The first completed backfill receipt compares the prior saved categories with
the completed enrichment. Refresh receipts separately compare the latest two
publications. Added provenance alone contributes zero category changes.
Comparisons between visual and derived stages describe only the people and
photos with qualifying evidence in this library.

The review query also had a source-scope lookup that scanned the entire identity
inventory once for each candidate photo. SQLite's query plan confirmed the scan.
An equivalent indexed lookup by native asset ID and checksum returned exactly
the same 128 photo IDs in forward/reverse testing. The previous two timings
were 0.850 and 0.787 seconds. The replacement took 0.0092 and 0.0003 seconds
on those inputs, and 0.082 seconds for the source fence on 71,225 photos.
These timings measure the scope lookup, separate from the full review request.

One early camera clock provided a concrete counterexample to relying on
matching EXIF and Takeout dates. Numbered files in an owner-disputed year
followed files that the owner had dated to later years. The enrichment now
withholds the disputed chronology when two distinct, consistently ordered
reviewed frames in the same camera/file family contradict it. Each warning
stores the affected source and the native asset IDs of the reviewed anchors.
The check never assigns a replacement year. The review page displayed and
highlighted each of three different native faces in the same flagged photo.
In a separate two-person photo, each adult tag highlighted its own face.

To reproduce the transition counts, run
`python3 scripts/knowledge-index/memory-acceptance/report_age_tags.py` on the
private reader host. Add `--person` and the current Immich name to obtain counts
per prior and effective category, including distinct affected photos.

#### First completed library age pass, 2026-11-29 UTC

The scoped inventory contained 71,225 photos. All 82,808 current native face
detections across 31,385 photos received a decision. The other 39,840 photos
had no current face to tag.

| Comparison to the saved category | Faces |
| --- | ---: |
| Reclassified | 10,660 |
| Withheld a previously assigned category | 8,071 |
| Added a previously missing category | 12 |
| Unchanged | 64,065 |

The 18,743 changes affected 14,488 distinct photos. The conflict flag was set
on 17,915 faces. It can accompany a valid factual category when the saved
visual estimate disagrees. Final dispositions were 21,706 derived categories,
51,127 labeled visual estimates and 9,975 faces with no effective category.
The camera-sequence warning covered 431 photos. No model requests were made.

The storage-host pass took 32m08s including the early diagnostic restart.
It found 23,781 agreeing clock pairs, 462 disagreements and 7,142 cases with
insufficient capture metadata. Owner review, camera history and depicted dates
are applied after this step. A repeat completed in 27.725s. It reused 31,369
source-version decisions, rechecked 16 uncatalogued sources, and reproduced
the same evidence hash. Catalog lookup accounted for 19.637s of that repeat.

The first completed face projection took 3.454s inside the age calculation.
An independent SQL query reproduced all transition counts. A second publication
changed zero categories and returned the identical digest over all face tags,
current person IDs and geometry. The deployed reader returned the SQL totals
for all three tested name/stage/conflict views. We checked the named face on
every first-page card in each view (24 each).

The served [age backfill panel](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?var-photo_stage=library-age-tag-backfill&viewPanel=254)
on dashboard version 89 returned `complete = 18,743` changed and
`reused = 64,065` unchanged. The live Prometheus datasource matched all ten
first-pass counters in the sealed receipt.
