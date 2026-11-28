# Cricket D1 detailed design: effective claims and stored queries

Date: 2026-11-28 (America/Los_Angeles). Issue: [#250](https://github.com/homeiac/home/issues/250).
Status: **G4 submitted design; approval pending**. No implementation or evaluation.
[Fresh-review index](../reviews/cricket-g4-audit-index-20261128.md).

G3 `dd93685d24c175c56714e12c7246ba1174dd2740` was approved for design drafting
only in the [manager decision at `1122652b`](https://github.com/homeiac/home/blob/1122652b746b4dee0b7a58c7213b7492813cda95/docs/reviews/cricket-g3-review-20261128.md).
The [G3 architecture](../architecture/cricket-d1-g3-20261128.md),
[approved G2 plan](cricket-d1-baseline-g2-20261128.md) and
[G1 outcome register](../experiments/cricket-discovery-g1-20261128.md) remain inputs,
not modified approvals. Shared published baseline is `90c59ffa`; stage guidance is
unmerged. PR #301 remains `d4e98561`, unmerged and undeployed.

## Design decision and delivery boundary

For the bounded D1 consumer, propose a **full effective-row read in one operational
ledger snapshot**, adapting the existing `search.rows` transaction. Do not put a
new partial index in front of current corrections. This is a correctness/reuse
choice for one bounded album, not a measured latency or scaling result. Stored
canonical queries are a distinct view of independently verified scene revisions;
they must not disguise pending local changes as published truth.

This design specifies candidate contracts for per-claim support and relationships,
not facts discovered about the library. B01–B03 can change which evidence classes
are adequate and whether the slice warrants implementation. Until those activities
are explicitly authorized and completed, support-policy calibration, actual source
timing, domain vocabulary mapping and semantic utility remain provisional. Missing
evidence is returned as unknown/unavailable, not manufactured by a query.

The first implementation candidate, if separately authorized, is a disposable
adapter/fixture slice using retained ledger/API/writer code, with zero media/model
work and no production binding. It would verify the contracts below, not establish
D1 accuracy or deploy a shared registry. Actual production integration additionally
requires A01–A03 bindings. The manager must name any permitted next execution scope;
this document grants none.

## Existing source and adapter seams

Current source is the unchanged G3 base. Retained UI/API/search/export source is
`d5eeda7bca28d238d828d120c38339f7846a6ede`; paths below are under
`scripts/knowledge-index/`. Preserve that compatibility worktree and installed
readers. The historical merged-server hash from G3 is not present-day equivalence.

| Seam | Existing behavior | Designed adapter/change, conditional on implementation approval |
| --- | --- | --- |
| `cricket/ledger.py::_effective`, `revise`, `propose` | Latest proposal plus explicit overrides; optimistic event revision advances on corrections and new proposals; accept copies all fields | Read full proposal identity/payload/evidence, overrides and revisions consistently. Keep existing field validation and IDs. Per-claim support must be explicit; `confirmed` alone is not proof of actor, role, dismissal or credit. |
| Retained `cricket/search.py::rows/search` | Full scoped effective-row scan inside a read transaction; broad legacy categories; replacement Parquet export | Preserve Q0 behavior. Add separate Q1–Q4 policy names and computed support view over stored assertions. Scan every permitted current event before filtering; no decode, embedding, model or reanalysis. |
| Retained `cricket/api.py` | Configured owner, original byte-range playback, optimistic correction API, explicit clip export | Extend event/query response with claim/link state and watermarks; add explicit scoped claim review/clear operation only after representation review. Existing generic accept remains backward compatible. Never infer caller identity from request owner fields. |
| `cricket/openlabel.py::scene/publish` | Stable action/outcome IDs per event; scalar credit, outcome link, native binder; producer conflict gate | Preserve stable IDs and existing fields. Add support/evidence references through a versioned adapter if approved; do not reinterpret existing outcome relation as a verified delivery link. Strict projected queries require explicit relationship support. |
| `cricket/publication.py::snapshot/enqueue/_current/deliver` | Frozen intent; source/job/correction/native-registry check; SQL commit and separate read-only readback while holding ledger write lock | Extend the frozen snapshot with all relevant rule/support/profile inputs; access checked independently. Retain fencing and bounded retries. No new production target selected, no fabricated legacy completion. |
| `memory-acceptance/openlabel_album.py`, reference schema | Existing scene writer/native binder; `media-observation-reference.schema.json` points to saved scene collection/UID/revision | Reuse schema pin and supported references. Proposed support envelopes must pass pinned schema and independent round-trip checks before canonical use. Do not add a second scene store. |

## Candidate representation v1

These are wire/logical types for review, not created tables or an approved shared
schema amendment. JSON is UTF-8, finite numbers only, canonical key order for
digests. Absence is not false; null values carry a reason. Digests identify exact
serialized records/bytes, never substitute for retained bytes or native IDs.

| Record | Required fields and constraints |
| --- | --- |
| `SourceRef` | Trusted `owner`, native `asset`, `source_version`, `fingerprint_kind`, `stream`, `media_kind`; optional verified byte digest; access authority reference. Stat size/mtime remains labeled stat. Component/depiction scope and geometry/date provenance retained where applicable. |
| `OccurrenceRef` | `owner/album/asset/event_id`, current source version, occurrence kind, observed interval reference and distinct playback bounds. Stable existing event ID; not a track, face, reference annotation or analysis-window ID. |
| `TimeRef` | `basis` = observed PTS / reviewed source seconds / requested seek / unknown / still; source stream, nullable integer PTS + rational time base, nullable seconds interval, uncertainty, mapping version and observed coverage. No synthetic PTS conversion from a rounded seek. Still has no timed delivery. |
| `EvidenceRef` | Opaque private immutable record/byte reference, digest, source/profile/version, observed interval/geometry, evidence class, coverage and author/producer. Preview bytes and uploaded native-frame bytes have separate hashes and actual native IDs. A semantic claim cannot be supported by an inaccessible/mismatched reference. |
| `Claim` | Stable claim ID, revision, occurrence/participant target, predicate, typed value, evidence refs, support basis, dependency tuples, author/profile/policy version, supersedes/clear state. Predicates: bowling action/role, bowler identity, dismissal occurrence, dismissal method, bowler credit, delivery association. Participant slots distinguish bowler and dismissed batter. |
| `SupportView` | Derived state = supported / suggested / unknown / conflicting / stale / cleared; reasons and exact dependency digest. `supported` requires eligible evidence under a frozen policy or an explicit scoped human assertion, matching current values/source/dependencies. Do not store a confidence number as proof. |
| `DeliveryLink` | Stable relation ID; action occurrence, outcome occurrence, source/stream/shot, participants, observed evidence refs and dependency tuples. Supported association is explicit; same file, nearest time or padded overlap alone is insufficient. Multiple compatible episodes remain ambiguous. |
| `EffectiveView` | Existing effective values plus claim/link views, original proposal/raw-response identity, correction revision, dismissed/superseded/manual flags, source/rule/support/profile digests. Field value and support are independent: a user value is retained even when a dependent claim becomes stale. |

The operational candidate is an append-only claim/review extension **inside the
existing ledger**, not another canonical scene database. An append identifies event,
claim, claim revision, typed payload/dependencies, review operation, editor and parent
correction revision. Review operations join the existing correction transaction and
history; derived support views are disposable. Canonical publication serializes the
effective claim envelope through the existing writer. Physical DDL, exact vocabulary
release and owner/tenant constraints require A02/A04 review before implementation.

Legacy import creates no new support automatically. Existing values, evidence,
overrides, native IDs and proposal order are retained; missing dependency provenance
produces unknown support. A generic historical accept freezes values but does not
certify every claim. An existing explicit actor correction may remain a reviewed
actor assertion; it still does not certify bowling action, dismissal or same-delivery
credit. Ambiguous historical review scope stays visible for targeted review.

Proposed canonical mapping uses existing action/outcome IDs, typed action/event text
attributes for a versioned claim envelope, and explicit relation IDs with evidence
references. It does not create an Immich object for a named person lacking a native
detection. `media-observation-reference` addresses an existing scene UID/collection
and private evidence ref; internal claim IDs are not passed off as native face IDs.
If the pinned schema/consumer cannot round-trip this mapping, keep local suggestions
and report canonical support unavailable; revise the mapping with K/G before use.

## Support policy and same-delivery rubric

Policy ID candidate: `cricket-d1-support-v1`, initially provisional. Freeze its
accepted evidence classes and author/rubric versions before any scoring. Existing
VLM agreement, a transcript word, reaction timing, whole-event accept, detector ID,
or tracking continuity alone cannot certify the combined wicket claim.

| Claim | Positive evidence required | Counterexample / unknown |
| --- | --- | --- |
| Bowling action/role | Original temporal observation of the delivery action with source interval, or a later locally validated evidence class explicitly admitted by the policy | Still posture, camera motion, another person's action, obscured action remain suggested/unknown; identity alone does not establish bowling. |
| Adil as bowler | Explicit scoped reviewed identity on that action, or compatible current native identity evidence plus supported participant/action association | Album batter assumption, anonymous track, helmet alone, non-striker/other bowler cannot satisfy it. Preserve identity uncertainty without hiding broad bowling candidates. |
| Completed dismissal | Supported completed result, separate from visible delivery, appeal or attempt; record dismissed participant and method when known | Celebration, stopping running, attempted run-out or off-camera result without corroboration remain unknown. A team dismissal can be known while credit is unknown. |
| Bowler credit | Supported dismissal method/result plus explicit credit assertion consistent with the frozen domain rubric and bowler participant | Run-out never passes this predicate. Another fielder's participation does not itself exclude bowler credit: caught/stumped cases require domain review separately from who touched the ball. Unresolved result/method remains unknown credit. |
| Same delivery | Explicit reviewed action/outcome association with source-time, shot/gap and participant evidence; unique eligible episode | Another ball, unrelated later wicket, duplicate audio, an edited cut or ambiguous multiple deliveries cannot be joined by proximity alone. |
| Completed run-out | Supported dismissal method `run_out` and completed result on the same delivery, distinct from attempt | Attempt, unrelated later run-out, unknown completed result do not match. Credit remains separately labeled, never bowler. |

M reviews the method/credit rubric and distinction between observed action and
established result before B02 scoring; it is not presented as an exhaustive official
rules implementation. Evidence too weak to distinguish a method is unknown. Keep
method, outcome, credit, bowler and dismissed participant independently editable.

## Query predicates and API behavior

Names below are candidate new policy values; existing category URLs retain Q0.
`eligible` means source currently permitted, version compatible, video, event not
dismissed/superseded, and appropriate stored view available. `supports(P)` means a
current supported claim under the requested policy, including all dependencies.

| Query | Exact logical predicate |
| --- | --- |
| Q0 `legacy` | Existing category semantics, explicitly labeled legacy suggestions; no strict quality claim. Preserve existing batting/four/six/out/attempt filters. |
| Q1 `bowling_candidates` | Eligible event with stored effective role = bowling under declared suggestion policy. Unknown actor allowed. Photos may appear in a separate activity view, never in the timed-delivery denominator. |
| Q2 `adil_bowling_supported` | Eligible AND supports(bowling action/role) AND supports(bowler = scoped Adil person ID). Requires both independently; no album batter-rule shortcut. |
| Q3 `adil_bowler_wickets_supported` | Q2 AND supports(completed dismissal) AND supports(same delivery linking that action and dismissal) AND supports(credit = bowler, credited participant = this bowler). |
| Q4 `adil_bowling_runouts_supported` | **Q2** AND supports(completed dismissal method = run_out) AND supports(same delivery linking that action and completed run-out). Q4 inherits all supported action/role/identity requirements; attempted run-out and unrelated run-out excluded. |

Strict exclusion of an unknown is not a negative fact. Responses return matching
moments grouped by original, unknown/excluded-reason counts over the declared scope,
coverage status and query/view policy. Deduplicate event/window aliases through
existing reconciliation lineage, not by padded overlap. Do not silently merge distinct
deliveries. Distinct original counts and moment counts are separate.

Extend the existing query response logically with `view_kind` (local_effective or
canonical_verified), `policy_version`, `watermark`, `coverage`, and each moment's
effective values, claim/link states, observed/playback bounds and original handle.
Unknown policy returns a typed unsupported-policy response; missing index/evidence
returns unavailable/partial with reasons and no analysis dispatch. No raw library
paths, private evidence payloads or cross-owner cache keys appear in public responses.

Correction requests keep event revision and add an effective-state precondition
digest for new clients. A claim review additionally identifies claim ID/revision,
scope, value, evidence and dependency snapshot; clearing a claim is explicit and
different from deleting a field from a patch. Old clients can keep using scalar
edits, but their mutations conservatively invalidate affected support. Generic
accept does not silently invoke a claim-review operation. Conflicts return refresh
required with no partial save; the UI retains the unsaved draft.

## Dependency invalidation and undo

For each supported claim retain exact upstream `(id, revision, value_digest)` tuples,
source/profile/time mapping and evidence digests. Revalidation reads current tuples;
any incompatible dependency marks derived support stale/unknown without changing
explicit user values or deleting old evidence. Missing lineage never defaults to
supported. Recompute only these views, not extraction. Conservative invalidation is
acceptable; silent retention of incompatible support is not.

| Mutation | Revalidate / invalidate | Must retain |
| --- | --- | --- |
| Bowler/actor set or clear | Bowler participant, dependent delivery/credit claims; role support only if its evidence depended on that participant | Explicit new actor/clear; independent observed action and raw evidence |
| Dismissed-participant change/clear | Outcome participant, dependent action/outcome association and credit assertions that consume that participant | Explicit batter edit and independently supported bowling/other outcome facts |
| Role/action change | Bowling support and all Q2–Q4 dependent links/credit | Actor assertion and unrelated outcome evidence |
| Outcome/completion or method change/clear | Dismissal/method support, same-delivery outcome endpoint and credit/run-out predicates | Bowling action/identity and explicit outcome edit |
| Credit change/clear | Credit support and Q3; Q4 reevaluates completed method and link independently | Outcome/result and actor values; no automatic credit repair |
| Observed timing/shot/clock change | Association and participant evidence scoped to changed interval; dependent credit | Explicit timing and independent evidence, marked with old source scope |
| Playback padding only | Export/presentation generation; no semantic invalidation unless it actually changed an observed anchor field | Supported observed episode/link; existing manual bounds take precedence |
| Proposal/rule/profile/source change | Changed input-dependent support; rule only affects claims consuming it; changed source invalidates its time/evidence mapping | Original raw responses, frozen model subject, manual IDs/overrides; conflict if migration ambiguous |
| Evidence reference removed, ready state lost, native assignment changed | Every claim consuming that exact reference/assignment and its dependent links; unchanged ledger revision is no exemption | Independent explicit reviewed assertions, old evidence history if retention policy permits; never silently adopt a replacement identity |
| Dismiss/restore, split/merge, undo | Membership and dependent relation endpoints; restore/undo revalidate against current dependencies rather than resurrecting stale support | Append-only history and explicit previous values; no automatic transfer of edits to ambiguous children |
| Access revoke/delete | Deny all affected local/canonical/export/playback results regardless of old receipts; schedule only authorized lifecycle work | Policy-permitted minimal audit tombstone, not deleted private content |

Undo is a new correction revision referencing prior state, not deletion of history.
For the candidate extension, scalar and scoped claim-review before/after states are
recorded atomically. Existing undo behavior remains unchanged for old revisions;
new revisions must restore both value and review state then revalidate dependencies.
Two simultaneous editors using one precondition cannot both succeed. New proposals
advance the event revision and conflict with stale editors. Source/rule/external
dependency changes require their own preconditions even without an event edit.

## Coherent watermarks and transaction boundaries

Use a **revision vector**, not a single increasing integer that falsely equates
unrelated stores. Canonical serialization hashes bind each vector component.

| Component | Contents / authority |
| --- | --- |
| `L` local snapshot | Trusted owner/album; sorted current source versions and membership; event IDs/revisions/flags/overrides; latest proposal IDs and payload/evidence digests; scoped rule revision/value; relevant claim/review/dependency and policy digests. Captured in one SQLite read transaction. |
| `A` access snapshot | Current authorized source set and revocation/deletion generation from the acknowledged source authority, scoped to the caller. Exact provider/epoch semantics unresolved A01/A02; a cached inventory is insufficient. |
| `N` native dependencies | Scoped actual frame/detection/person-assignment IDs, current assignment revisions and source/profile bindings from the acknowledged native authority, for queries and publication. A local registry-file digest alone does not prove current assignments or access. |
| `E` evidence dependencies | Referenced immutable bytes/result digests plus current ready/tombstone/deletion state and generation from the retained-evidence authority. Unavailable or unverified current readiness cannot support a dependent claim. |
| `P` publication | Owner/asset/source, frozen `L` subset + applicable `N/E`, intent/scene digest, SQL scene revision, producer/vocabulary, independent verified receipt. Historical `P` cannot certify newer dependencies. |
| `X` projection | Immutable generation ID, manifest digest, exact scene/claim revisions and policies, source/access check provenance and build status. It is a projection, not a correction revision. |

`L` includes proposal content for explicit input provenance; normal `propose` and
reconciliation already increment event revision when adding a proposal. The draft's
earlier claim to the contrary was corrected after reading the complete write paths.
Scoped album rules, source and external support state remain distinct from event edits.
Locators need trusted validation but are not exposed in hashes returned to arbitrary
callers. Numeric counters, if later added, accelerate checking only after **all**
writers are mapped; legacy workers cannot silently bypass coherence.

Exact inspected source: [`Ledger._effective` at lines 299–312](https://github.com/homeiac/home/blob/dd93685d24c175c56714e12c7246ba1174dd2740/scripts/knowledge-index/cricket/ledger.py#L299),
[`propose` at 368](https://github.com/homeiac/home/blob/dd93685d24c175c56714e12c7246ba1174dd2740/scripts/knowledge-index/cricket/ledger.py#L368),
[`revise/accept` at 435/468](https://github.com/homeiac/home/blob/dd93685d24c175c56714e12c7246ba1174dd2740/scripts/knowledge-index/cricket/ledger.py#L435)
and [`publication.snapshot` at 49](https://github.com/homeiac/home/blob/dd93685d24c175c56714e12c7246ba1174dd2740/scripts/knowledge-index/cricket/publication.py#L49).
These motivate F06/F07/F09: new proposals advance the revision; source/rule/support
changes must not reuse old support/query/publication state merely because there is
no event edit. A generic accept must not turn unsupported credit into Q3.

Local query sequence:

1. Authorize trusted caller and obtain `A`; if the adapter cannot verify current
   permissions, return unavailable/denied. Source-owner approval of this API is A01.
2. Open one SQLite read transaction. Enumerate every event for the album, including
   new manual/corrected candidates; load source/rule/proposal/review rows consistently.
   Compute `L` and the complete dependency-key set; keep dismissed/superseded state
   in the digest. Close the transaction without making native/network calls inside it.
3. Acquire scoped current `N/E` snapshots for referenced native-backed/evidence-backed
   claims through approved metadata adapters. Compare assignment/value/digest/ready
   state to each claim's dependencies, then evaluate support and Q predicates. A
   reassignment invalidates only dependent native support; it does not relabel the
   event or erase an independently reviewed application identity assertion. Display
   name changes alone are not person/face reassignment. Unavailable/freshness-unknown
   native or evidence authority makes dependent support unknown/stale, with reasons;
   unrelated supported claims remain usable. No inference or detection is triggered.
4. Before release, recheck relevant `A/N/E` generations. On a changed known generation,
   discard and retry once from step 1; repeated change returns retryable unavailable.
   If a dependency authority becomes unavailable, withhold its dependent support
   rather than return the earlier supported result. Publication/readback runs separately.
5. Return an explicitly **as-of `L`** response with `A/N/E` check provenance. A later
   correction produces a later response; a page cannot claim continuous freshness.
   Follow-up correction/export operations require their current-state precondition.
   Each media/export request independently reauthorizes; old URLs are not grants.

This is not a distributed atomic transaction across SQLite and access services.
Its validity points are the final scoped authority checks, using their documented
revocation/assignment/lifecycle semantics. It is not one global simultaneous snapshot.
Native-backed support must be reported as of `N`; claims needing mutually atomic
external state require a coordinated epoch contract or remain unknown. If no
epoch/recheck contract can support the needed checks, that dependent strict path
is not ready; A01–A03 must resolve it before production.
Do not claim instantaneous revocation from periodic polling. Ledger changes after
the read are normal as-of behavior, not mixed revisions within one response.

Correction sequence: validate expected event revision and effective digest under
`BEGIN IMMEDIATE`; apply scalar/claim edits, dependency invalidation records and
append-only undo history atomically; commit. Return the saved revision/digest. A
publication obligation may be queued in that transaction, but model/extraction/SQL
network work must not be added to the user correction operation. Failed validation
or lock acquisition means **not saved**, not eventual silent success.

Retain existing scalar validator constraints: `wicket_credit=bowler` requires
`role=bowling` and `outcome=dismissal`; `run_out` credit requires run-out outcome.
A requested edit conflicting with those constraints is rejected atomically with
an actionable validation result. The UI can offer a combined patch with dependent
credit cleared to unknown, but must show that change for the user's save rather
than silently rewriting their correction. This scalar consistency check is separate
from support invalidation; a syntactically valid credit may still be unsupported.

Publication sequence preserves existing source/analysis/native completion gates:
freeze current `L` subset and applicable `N/E` into intent; verify owned target/access; reacquire
the existing ledger write fence, compare full frozen inputs, commit through the
producer gate, independently read the exact SQL revision/digest, then store receipt.
The proposed envelope must be included in `_current` equality, not checked only at
enqueue. Native/evidence dependencies require current authority checks before write
and after readback; changed or unavailable dependent state cannot earn a current
support receipt. Access revision changes cause denial/retry. No claim of cross-store atomic
visibility: a committed historical revision may exist before a receipt, but cannot
be served as the current supported view without verification/current access checks.

Keep the existing ledger lock through SQL write/readback for the first adapter
compatibility slice; do not prematurely replace it with weaker fencing. Existing
10-second statement/5-second SQL lock limits and three attempts are per-operation
behavior, not a whole-request bound. Correction UI must surface lock timeout as
unsaved. A06 requires measured contention and a whole-attempt cancellation/drain
budget before production; if this fence cannot meet it, redesign and re-review the
publication boundary rather than silently remove the lock.

Canonical query sequence first enumerates the complete current requested scope from
`A` plus the membership/source/event set in one `L` snapshot, independently of `X`.
Then select immutable `X` and verify its exact `P` receipts. Compute set differences:
authorized current sources/events absent from `X/P`, indexed events no longer current
or now dismissed, and intersection entries whose source/policy/claim/dependency
digests differ. A source with no events still needs explicit coverage/publication
state; absence of rows does not mean analyzed-negative. New manual events or newly
added source members cannot vanish because an old projection never indexed them.

Acquire/recheck current scoped `N/E` for native/evidence-backed projected claims,
using the same failure and independent-reviewed-identity rules as local queries.
Recheck `A/N/E` before response. Native reassignment after publication with unchanged
`L/A` invalidates dependent support; an old SQL receipt cannot override it. Mark
affected current scope stale/pending-publication/unknown and exclude unsupported
strict matches. Return authorized missing/stale coverage separately; unauthorized
sources and their counts are never exposed. Verified unaffected matches may return
with explicit partial coverage, never a complete negative for withheld scope.

The local view remains separately labeled. For this slice propose **no live overlay
onto canonical X**; this avoids missing newly matching corrections. A future overlay would
need union(base candidates, all changed/new event IDs) with complete membership
re-evaluation and its own fixtures/review.

## Retention, migration and recovery protocol

Reuse private immutable files plus canonical manifests; no new storage product is
selected. Candidate artifact key: owner-scoped byte digest, with separate immutable
source/profile/time/geometry bindings. A shared byte blob can have multiple occurrence
bindings; it is never an occurrence or named identity. Concrete service path, schema,
encryption/access/backup owner and quotas remain A03, blocking production use.

The candidate manifest writer and collector share a per-artifact lock/fence through
the acknowledged canonical authority. Writer: stage exact bytes, fsync/verify digest
and length, atomically publish immutable object, then commit ready manifest and
dependencies while fenced. Pin creation locks and rejects tombstoned/deleting objects.
GC: mark eligible unreferenced object, wait approved grace, reacquire fence, recheck
references/leases, mark deleting, remove bytes, finalize deleted. Readers require
ready plus current access, and acquire an in-flight read lease under the same fence
before fetching bytes; GC must respect that lease. A crash after byte publication leaves a recoverable orphan;
a crash during delete cannot restore ready without verifying bytes. Batches/leases
and transaction boundaries need adapter fixtures; no object deletion runs here.

Pin exact inputs for retained results, reviews/highlights and native-frame bindings;
temporary previews can expire separately. Do not reconstruct missing bytes from a
recipe and call it reuse. Raw-response reinterpretations bind original response
digest, frozen model subject and exact per-window context digest. Replacement bytes
must create a new generation and invalidate dependent interpretation; PR #301's
immutable-answer assumption remains until A07 recovery is implemented and reviewed.

Migration admission sequence, not an executed rollout:

1. Resolve A01/A02 actual GUI/export/writer owner, release/module hashes and all
   SQLite writers/readers; retain compatibility refs. Back up using the existing
   online SQLite backup helper to a new private file and verify restore/integrity.
2. In a disposable copy, add versioned operational extension and backfill **unknown
   support only** for missing provenance. Keep event/proposal/revision IDs, explicit
   clears, manual/dismissed events and immutable raw answers unchanged. No schema
   initialization helpers against production while planning.
3. Round-trip through the pinned OpenLABEL adapter in an isolated approved service;
   compare scalar fields, claim IDs/dependencies/native IDs/nulls/time precision and
   independent readback. Producer conflicts remain blocked. Do not invent native
   completion for cricket-v1 or use isolated tests as production admission.
4. Build full replacement projections from retained verified records. Validate
   counts, manifests, correction membership/deletion and query fixtures before an
   atomic reader-generation switch. Source policy tombstones outrank old backups.
5. Coordinate all writers before changing schema/API. Deploy only through reviewed
   existing guarded GUI integration/GitOps path with owner approval, bounded drain,
   release backup and rollback. Never replace the newer shared photo frontend.

Rollback changes code/projection reader generation without overwriting newer
corrections. If old code cannot read the extension safely, keep the compatible API
or maintenance hold; do not restore a stale ledger over live writes. Recover
commit-before-receipt by exact scene digest plus independent readback, not by counting
a second completed source. A stale intent is superseded/conflicted, not edited in
place. Restore manifests/bytes/corrections together, recheck access/tombstones and
rebuild indexes with zero analysis.

## Evaluation and acceptance fixtures

All fixtures below are **specified, not created or run**. Synthetic adapter fixtures
test mechanics only; private temporal references require separately authorized B01–B03.
Retain G2 DEV/HOLD/targeted separation, 20-original/30-minute unique-video/90-active-minute
per-reviewer caps, blinded first passes, exposed-source accounting and original
labels plus versioned adjudication. Do not substitute hard cases after scoring.

Reference row design: source/version/session/partition, reviewed original ranges and
unreviewed gaps, reviewer/rubric/version, action interval with uncertainty, bowler
identity evidence, dismissal participant/method, credit and explicit delivery link,
acceptable playback interval, each field's known/unknown reason. Annotation IDs are
private reference IDs. No proposal/correction payload is shown before both label
sets seal. Proposed result row separately pins raw proposal/interpretation and all
dependency versions; scoring does not mutate either set.

Matching is one-to-one within source/session and supported observed delivery identity,
not playback overlap. Preserve ambiguous many-to-many pairs unscored/unknown in
declared coverage; they do not disappear from the denominator. Resolution-aware
boundary comparison uses recorded annotation uncertainty; no inherited two-second
reconciliation heuristic becomes an accuracy tolerance. A numeric tolerance, if
needed, is frozen on DEV before HOLD with rationale; do not choose it from scores.
Full-source watched coverage defines delivery recall. No-delivery time and ordinary
non-wicket opportunities have separate false-positive denominators; unknown credit
and unreviewed time are separate, not correct negatives.

| Fixture ID / outcomes | Input/counterexample | Required observation and verifier |
| --- | --- | --- |
| F01 O01/O04 | Same source contains supported Adil bowling plus unrelated later wicket; two same-role bowlers | Q2 may match first action; Q3/Q4 require explicit correct delivery link, no first-actor propagation. I synthetic adapter; M temporal reference under later approval. |
| F02 O04 | Supported Adil action, ordinary bowled or caught/stumped dismissal credited to bowler; another fielder participates; stumps broken/celebration without established result | Q3 can match when completed result/credit/link supported; fielder identity does not replace bowler. Method-looking visuals alone do not establish dismissal. M rubric review before scoring; unknown method retains unknown. |
| F03 O04 | Completed run-out, attempted run-out, off-camera unknown result | Q4 requires Q2 plus supported completed same-delivery run-out; completed run-out never Q3; attempt/unknown separate. Test unsupported role with known Adil to ensure Q4 rejects. |
| F04 O01/O02/O03 | Helmet, silent/ordinary delivery, photo posture, scoped featured-batter rule | Unknown bowler stays Q1; no rule-to-bowler or photo-to-delivery promotion. Existing batting/four/six filters preserved. M reviews original temporal evidence only when authorized. |
| F05 O05 | Long video, multiple deliveries, cuts, duplicate/boundary speech, off-camera aftermath | Explicit episode/gap/clock support; no padded overlap joins. Ten seconds before observed run-up where available, clipped at zero; unknown run-up labels that guarantee unavailable while preserving the existing release-only approximate 15-second fallback where available. It remains approximate/editable, not observed run-up. Retain aftermath/full original; manual bounds survive. |
| F06 O06/O08 | Bowler or dismissed-participant/role/outcome/credit/observed-time edits and clears; evidence reference removed; generic accept of unsupported credit | Each invalidation row exercised; explicit edits survive; incompatible credit/link loses support; generic accept does not certify credit. Newly matching corrected/manual row enters local full-scan query, former match leaves. I tests, K reviews. |
| F07 O06/O08 | Two editors, normal proposal update, source/rule/support changes without event edit, undo after new source/profile | New proposal increments event revision; independent state changes also fence stale support. Optimistic full-state conflict; one write or none, no partial value/support update; undo preserves history without reviving stale support. |
| F08 O06/O07 | Rerun, dismissal/restore, split/merge and ambiguous candidate match | Stable IDs/overrides/manual events retained; touched conflicts remain reviewable; no duplicate membership or automatic edit transfer. Existing reconcile fixtures extended, not rewritten around new IDs. |
| F09 O07/O08 | Current correction after verified receipt, new authorized source and new manual event absent from old X, missing/new projection generation | Enumerate A+L before X: exact missing-source/event set and stale intersections report lag; no unauthorized counts. Old P stays historical; local result reflects edit. Cold query/rebuild dispatches zero decode/model/encoder work. I instrumentation, K consistency review. |
| F10 O07/O08 | Revocation/deletion during query, old export URL, source restored from old backup | Final access recheck denies/retries; each playback/export reauthorizes; tombstones prevent resurrection. Missing authority/epoch fails readiness, no invented permission. |
| F11 O07 | Publish crash before/after SQL commit, another producer, native assignment change after verified P with unchanged L/A | Digest retry and separate readback; stale intent conflicts; both query views recheck N and withhold dependent identity/credit, not auto-relabel. No duplicate completion/no producer overwrite; actual native IDs retained. Isolated PG fixture, no production target inferred. |
| F12 O07/O09 | Byte-publish/manifest crash, GC pin race, raw-response replacement, missing retained blob | Ready never references missing bytes; pins/leases fence deletion; new raw digest cannot reuse old interpretation; regeneration not cache hit. A03/A07 owned fixtures. |
| F13 O09 | Slow SQL readback holds ledger lock; queue saturation/cancel; missing trace parent | Correction explicitly unsaved on timeout, no duplicate retry; bounded stop/drain, stage causality visible, no production-success credit from replay. Incumbent owners approve measured budgets before live use. |
| F14 O07/O08 | Component face in collage, native mismatch/unavailable authority, display-name-only change, independent explicit reviewed identity, removed/not-ready evidence, another owner's identical bytes | Dependent native/evidence support withheld in both views, independent current reviewed identity retained; display name does not change identity. No carrier action/date transfer, invented native identity or cross-owner disclosure; physical/depicted/date scope preserved. K reviews round-trip. |

Semantic pass criteria are outcome-based and declared before execution: no asserted
supported result without its required supported predicates; unknowns honestly
reported; corrections usable and persistent; bounds and review effort evaluated on
the declared cases. Empirical precision/recall/time-to-usable and manual comparison
remain measured results with denominators and uncertainty, not invented thresholds.
Structural fixture success cannot certify semantic accuracy. If no usable D1 case
is supported, report coverage hold and discriminate the failure layer before choosing
new extraction/model work. No new model family is selected by this design.

## Tracing, controls and owned dependencies

Required trace path for the proposed local query: API authorize -> source access
snapshot -> SQLite snapshot/full effective rows -> scoped native/evidence dependency
snapshot -> support evaluation -> predicate/grouping -> authority rechecks -> response. Original playback/export are
separate child/request paths. Publication: frozen intent -> source/native/current
fence -> SQL producer write -> independent readback -> receipt -> projection build/
validate/switch. Verify caller propagation; module presence is not instrumentation.

Record private correlation IDs and policy/profile/mode, stage elapsed/wait/lock times,
rows scanned/returned, bytes, retry/cancel/error class, withheld source count,
watermark lag and verified output. Never put personal names, media text/paths or
high-cardinality source IDs in public metric labels. Count reused/replayed outputs
separately from unique verified production. Compare paired stage evidence before
attributing a bottleneck to CPU, GPU, network or storage.

Initial design limits: one album per query, one consistent full scan, at most one
access-race retry; existing correction transaction and publication retry fences;
one projection generation build/switch at a time per owner/album. These are bounded
algorithm choices, not new resource allocation. Query rows/response bytes/deadline,
writer concurrency, end-to-end publication/correction deadlines, retained-byte quota,
GC grace and drain timeout require measured owner-approved values in A06 before
production. Fail closed on missing required execution configuration, surface retryable
unavailable, and never truncate silently or count incomplete coverage as full.

Bounded scan behavior: configure maximum scoped rows, materialized bytes, response
bytes and wall deadline before admitting the query. Stream rows inside the single
snapshot and count before appending; detect a row-cap overflow with a cap-plus-one
probe. Use SQLite progress/cancel checks plus elapsed-time checks around non-SQL
support/grouping work. On any cap/deadline/cancellation, close the transaction,
discard the incomplete match set and return `scope_exceeds_budget` or
`retryable_unavailable` with no completeness claim. No fallback index, background
analysis or silent prefix results. An explicitly narrower requested scope can be
retried only with its own declared denominator. F13 includes cap-minus-one, cap,
cap-plus-one, cancel during SQL and cancel during grouping; measure actual memory
and duration later rather than claiming the scan is fast enough from source count.

| Dependency | Owner / concrete deliverable | Required before |
| --- | --- | --- |
| A01 consumer/access binding | I coordinates named GUI/export/source-access owner, current release/module/writer inventory, access/revocation contract and compatibility acknowledgment; M history/K review | Affected implementation and any served integration. Repository route is not authority. |
| A02 canonical binding | I coordinates named PostgreSQL service owner, exact schema/tenant/write/read roles, producer policy, backup/migration and approved support-envelope mapping; K/G review | Canonical extension implementation/service writes; isolated adapter work must name disposable target separately. |
| A03 retention | I + acknowledged storage operator specify private path/manifest lock service, quotas/grace/backup and F12 crash/GC/restore evidence; K/G approve shared change | Production retained-artifact protocol; G1 private fixtures are not its deployment. |
| A04 representation/rubric | I/M freeze support classes, method/credit/association and temporal uncertainty; K/G approve canonical mapping after evidence audit | Semantic-dependent fields/policy promotion; candidate types here remain provisional pending B01–B03. |
| A05 audit execution | G explicitly admits bounded B01–B03; I/M/challenger fulfill reference/scorer roles and R01–R07 with blinded labels | Any cohort/snapshot/annotation/evaluation. Design fixtures do not authorize collecting them. |
| A06 operating profile | I + current service owners register actual-path row/byte/time/concurrency/drain budgets and measurement receipts, correction-lock disposition | Production checks/admission; no guessed latency SLO or capacity. Protect 4 Metal / 3 RTX / CPU 0 and scheduled reservations. |
| A07 recovery | I supplies digest-bound raw/context lineage and immutable generation recovery with F12 before enabling replacement | Any raw-answer repair/replacement; PR #301 unchanged. |

Next checkpoint request: review this exact G4 design and determine a **named bounded
next scope**. The independently proposed smallest action is the G2 B01–B03 evidence
audit only if temporal access, reviewers, blinding and caps can be admitted; otherwise
retain the semantic hold and resolve the missing prerequisite. Disposable adapter
implementation would be a separately named alternative, not automatic advancement.
No schema migration, service/device/feed work, inference, PR #301 changes, merge or
deployment is implied by design approval. Coral ownership/readiness and still-fawn
storage issues remain deferred to their separate owners and trial/repair decisions.
