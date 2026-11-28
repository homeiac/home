# Cricket G2: bounded existing-evidence audit and consumer plan

Date: 2026-11-28 (America/Los_Angeles). Issue: [#250](https://github.com/homeiac/home/issues/250).
Status: **submitted plan; G2 approval pending**. Nothing in this plan has been
executed. The requested next scope is G3 architecture drafting; any bounded
investigation also needs an explicit scope in the manager's decision.

G1 was approved at `e946409d1896b65c59a6a55b5c150fc936fa7131` for planning only.
The [manager decision](https://github.com/homeiac/home/blob/9b647119ab33c6e4bbfc13e417d5f76954b83d46/docs/reviews/cricket-discovery-g1-20261128.md#resubmission-decision-g1-approved-for-g2-drafting)
is on an unmerged guidance branch; published shared contracts remain `90c59ffa`.
This plan follows that explicit decision and its G1–G7 gate sequence without
claiming the guidance branch is deployed. [Audit entry point](../reviews/cricket-g2-audit-index-20261128.md).

## Decision sought and scope

Answer G1's D1: **can retained evidence yield a useful, correctly attributed
same-delivery Adil bowling wicket, with bowler credit and usable bounds?** Separate
run-outs, another bowler's wicket, unrelated later dismissals and unresolvable
evidence. The audit must also expose missing ordinary/silent deliveries and compare
the proposal's usefulness with simply opening the original. It is not a search
only for positive wicket examples or a contest among model families.

The next decision is where the existing path fails: source/evidence availability,
interpretation, participant/event association, presentation, correction/query or
publication. Those findings can justify a later bounded change; absent outcome
labels do not by themselves justify new extraction or a different model.

Primary outcomes: CRK-O01/O04/O05, with O02/O03 as same-delivery counterexamples
and O06–O09 as mandatory correction, provenance, query and operation constraints.
O10–O12 (direction, technique, richer audio) retain G1's owned deferrals. Batting
and photos remain in the product scope, even though D1 prioritizes bowling credit.
No new coaching rubric or audio model becomes a prerequisite for this audit.

The proposed bounded deliverable is a private source/evidence crosswalk, reviewed
reference ledger with unknowns, a paired saved-result/original audit, and a decision
record. A subsequent implementation slice would carry sufficient retained evidence
through the existing review/correction consumer and owned canonical adapter; it is
separately gated. PR #301 remains frozen at `d4e98561`, unmerged and undeployed.

## Ownership and sequence

I is this implementation chat (`01a2234f-7b69-78a1-99cd-3e11a4b32789`), sole
delivery owner. M is cricket mentor `01a21e26-bfbf-7522-acd5-513faf00800f`;
K is Knowledge Index reviewer `01a1f08c-ca6b-7f90-b7cc-f25aed8a9262`;
G is manager `01a22334-71a9-75b1-a461-a7f40301aa39`.

M explicitly accepted prospective independent temporal/semantic review, conditional
on later execution approval and usable original playback/audio. K accepted G2
identity/correction/storage/query review, explicitly excluding production service
or write ownership. Both acknowledgments occurred during G2 planning on this date;
neither reviewer has performed the proposed evaluation. I is first annotator and
fixture custodian; M independently annotates/reviews sources before seeing model
proposals. The existing `independent_challenger` accepted the prospective scoring/
denominator auditor role, conditional on execution approval and frozen R02–R04
access; it is not a substitute semantic oracle. If a named reviewer cannot access
temporal evidence, retain unknowns
and stop the affected acceptance claim; do not replace motion review with stills
or model agreement. The user is not required to supply labels.

| Slice | Outcomes / planned result | Dependencies and accountable owner | Planned receipt / permitted stage |
| --- | --- | --- | --- |
| B01: establish evidence lineage | O01/O04/O07: exact source/version, original playback, saved answer/window/profile, current correction and access crosswalk | I; preserve G1 manifests and read-only authority boundaries. Need an approved consistent copy/export of current operational ledger; local bootstrap ledger with zero events is insufficient. K reviews identity/scope. | R01 lineage/availability manifest, R02 split; architecture can specify it under G3, actual collection only under explicit investigation approval. No new inference. |
| B02: freeze protocol and bounded reference cases | O01–O05: source/session-separated membership, independent observed claims, unknowns, ordinary/rejected-window coverage | B01; I first annotator, M independent semantic reviewer, scorer role acknowledged. Full original playback and exact review coverage recorded. | R03 blinded annotations and adjudication history. Requires explicit bounded evaluation authorization; drafting this protocol is not execution. |
| B03: compare existing outputs and review paths | O01–O05/O09: measure accepted/missed/unsupported moments, attribution, bounds and review effort; classify failure layer | B02 labels/rubric frozen before saved-output scoring; exact baseline profiles and all exclusions fixed. I scores, challenger audits denominators/matching. | R04 per-case scores, R05 timings/coverage; no model or analytical decode. Report inconclusive cells without filling them by inference. |
| B04: design smallest retained-result consumer path | O06–O09: selected sufficient evidence -> effective corrections -> stored query with original playback -> owned canonical publication/readback | B01–B03 discriminate semantic needs. I owns plan/design, M/K review, actual production writer/service owner remains unresolved. Existing `Ledger`, native binder/writer and review UI reused. | R06 architecture/design acceptance map at G3/G4; local implementation/checks only after G4; G5 exact-head review. No new canonical store or UI rewrite. |
| B05: reconcile decision and request next scope | All selected outcomes: supported conclusions, unresolved cases, one justified next slice or no-change/coverage hold | B03 plus B04 dependencies. I records tradeoffs; G decides advancement with independent review. | R07 decision record, exact revision and open gates. A model/readiness trial, if justified later, needs its own profile/data/resources and authorization. |

B04's semantic-dependent choices follow B03. G3 can describe the unchanged
authority/reuse interfaces and alternatives before B03; it must leave those
choices conditional. Thus no requirement to execute an audit merely to draft the
architecture, and no assumption that G2 approval grants a runtime experiment.

## Fixture and source/session protocol

Reuse G1's private archive under
`~/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-28/`.
The approved G1 record pins `g1-registration/fixture-reference.json` (digest
`92447015d1c703b816319754c907bf7928128ba37ed30cc046805d1603cfe383`) and the hardware
manifest (digest `be944a0d4de6871bcb96e3b1e6c4609d4de79775117f1d19995d700de328a313`).
Those are existing evidence, not the new audit results. No new cohort is selected
or truth label populated by this plan.

Proposed bounds below limit review work; they are not quality thresholds or a
statistical claim about 1,500 originals. Execution approval must explicitly name
these limits or replace them before selection.

| Cohort | Proposed bound and selection | Use and exclusions |
| --- | --- | --- |
| CRK-FX-DEV-01 calibration | Up to 2 videos and 2 photos from the already exposed 16-source development/reuse fixture | Resolve annotation instructions and consumer task mechanics only. No holdout score; freeze protocol amendments before moving on. Preserve the full original 16-member fixture unchanged. |
| CRK-FX-HOLD-01 audit | Up to 10 videos and 2 photos, drawn from source/session groups outside development, reference portraits and historical tuning | Frozen before labels/proposal scoring. Select by metadata/coverage, not a model's successful result. Include short and long/multiwindow sources, speech/no-speech/unknown-audio, and rejected/no-proposal windows. Full recordings define the moment denominator. |
| CRK-FX-DIAG-01 targeted cases | Up to 4 additional videos if the audit lacks D1's specific positive/counterexample/unknown conditions | Curated by M only after the holdout split is sealed. Known wicket/run-out/other-bowler examples may be used as diagnostics; never add them to a probability/prevalence or holdout-recall claim. Missing cases stay missing after the cap. |

Combined cap: 20 distinct originals (at most 16 videos and 4 photos), at most
30 minutes of unique source video, and at most 90 minutes of active review per
semantic reviewer. Log interruptions separately. Stop at the first cap and report
partial coverage; no silent replacement of hard/long/inaccessible cases. If completing
the required full-source review would exceed the cap, defer that entire source's
semantic completeness claim and retain it in availability accounting. Request a
new bounded scope only if the missing evidence would change the decision.

Selection procedure to specify in G3/G4 and execute only after approval:

1. Freeze inventory, access/source versions, ledger snapshot, rubric and exclusion
   roster before reading candidate labels. Separate original assets from native
   uploaded frames and derivatives. Preserve existing correction revisions.
   During B01, I and M may inspect only lineage IDs/digests, profile and coverage
   metadata, not saved proposal or correction payloads. Seal those payloads without
   displaying them, or use a separate custodian. They stay masked until both
   first-pass reference annotations are sealed. Any accidentally exposed source
   is marked exposed and cannot remain an untouched holdout; retain its disposition
   and do not substitute another source after scoring has begun.
2. Build recording-session groups using supported capture/sequence provenance.
   All windows, alternate encodes, adjacent pieces of one recording, reference
   frames/portraits and known tuning sources stay in one partition. File identity
   alone is insufficient. Uncertain session membership is conservatively grouped
   with possible relatives or excluded from holdout with a reason. Do not infer
   sessions from depicted dates or carrier images. A filename/date heuristic is
   evidence to review, not verified session identity.
3. Within eligible groups, use a recorded deterministic selection seed and metadata
   strata. Aim for at least three long/multiwindow videos and three no-speech/no-audio
   videos, allowing overlap; include short originals and available incomplete-audio
   cases. These are selection aims, not claimed semantic tags. Record eligible and
   selected counts, conflicts with caps and missing strata. Do not replace selected
   failures with easy cases. If source separation cannot be established, report a
   development audit only, with no holdout claim.
4. I and M review each selected recording end-to-end independently, including quiet
   intervals and the full aftermath. Log watched ranges and playback/time resolution.
   Mark observed ordinary deliveries, helmet/distance, camera motion/cuts, multiple
   people/deliveries and off-camera outcomes; these must be observed, not inferred
   from a duration bin. Photos have explicit still semantics and no motion/outcome
   ground truth. Retained frames may support inspection but cannot replace full
   temporal coverage. Inaccessible originals yield an availability gap.
5. Seal both first-pass annotations before revealing saved proposals/corrections to
   annotators for comparison. Preserve versioned adjudication reasons and original
   disagreement. Existing user corrections enter as a separate authoritative product
   field, not automatically as independently observed visual truth. Reviewers declare
   prior exposure; exposed sources move to development/diagnostic use before scoring.

“Rejected-window audit” means reviewing all time ranges of each selected complete
recording, including ranges for which no proposal was retained. Report how many
observed deliveries fall outside saved suggested windows, plus total examined
source duration. No-proposal is not proof of a successful negative. Genuine ordinary
deliveries and scenes with no delivery remain accounted for using different units:
delivery recall uses observed deliveries; no-delivery intervals contribute reviewed
source/time exposure for false positives. Ordinary non-wicket deliveries are D1
negative opportunities, not missed wickets. Unknown actor/credit opportunities and
incomplete workflow coverage are separate counts. Freeze these per-query denominators
in R02 before scoring; no outcome label is manufactured to fill a positive cell.

## Reference claims, matching and uncertainty

Each reviewed episode has a private reference ID independent of production event
IDs. Record source/version, reviewed interval, observed action interval, any run-up/
release/aftermath anchors with uncertainty, participants/roles and each claim's
supporting evidence. Keep actor, role, dismissal, wicket credit and their delivery
link independent. Audio may support a timed outcome suggestion without identifying
the speaker or proving its result. A photo never supplies temporal anchors.
G3/G4 must define the evidence/rubric for bowler credit separately from team
dismissal and the fielder's action, and distinguish a visibly observed delivery from
an officially supported result. Retain off-camera or unsupported scoring outcomes
as unknown rather than inferring credit from who is celebrating.

Reference states are `supported`, `contradicted` or `unresolvable`, each with a
reason and reviewed evidence. Workflow states such as inaccessible/unprocessed/
failed/stale/partial are separate. `Unresolvable` does not mean a valid negative;
unknown credit is not run-out or zero wickets. An unresolved named bowler can still
be a supported bowling action. Do not infer bowler identity from the album batting
rule. Do not infer dismissal from an appeal or credit from proximity to a wicket.

One-to-one proposal/reference matching uses supported source/episode evidence,
independent of padded playback ranges. Preserve unmatched reference moments as
misses only where the baseline's processed coverage is established. Duplicate
proposals are counted, not deduplicated out of the error ledger. Ambiguous many-to-
many matches get explicit unresolved association rows and cannot transfer a reviewed
identity/correction. Existing reconciliation's two-second jitter is a compatibility
heuristic, not a newly accepted quality tolerance.

Record anchor intervals/resolution from actual playback. If precise timing is not
observable, report an uncertainty interval rather than inventing exact PTS or zero
error. Boundary reports separate inclusion of the delivery/aftermath, required
ten-second pre-run-up lead-in where available, clamp-to-start and manual edit effort.
B1's approximate release-only fallback remains labeled. A whole short original can
be usable without claiming precise event localization. Never join two deliveries
merely because their ten-second playback padding overlaps.

## Baselines, comparison and stop rules

There is no new-model candidate in this stage. Freeze the saved-result baseline
before revealing reference labels: source/version, actual producing code/profile,
original subject/context, retained raw response digest when available, effective
correction revision and analysis coverage. Prefer a coherent current deployed
snapshot whose provenance is verifiable; do not retrospectively pick the historical
configuration with the best labels. The 63 historical answer files span repeated
configurations and cannot be pooled as one baseline or assumed to cover the holdout.
Missing crosswalk/raw response is an explicit availability/provenance gap.

Compare two existing user paths on eligible sources:

- **Saved-result path:** use the frozen effective proposal/uncertainty view and its
  original playback link. Separate untouched proposals from corrected results.
- **Original path:** open the same original through the existing player and find the
  requested moment manually. Whole short clips are a legitimate baseline. Preserve
  the actual bounds/labels rather than constructing an ideal answer in advance.

The semantic scoring and user-workflow timing tasks are distinct. Log preparation,
reference annotation, result review, media wait and correction time separately.
For time-to-usable measurement, record whether a reviewer has already seen that
source, task order and caches. Counterbalance path order across source groups and
reviewers when feasible; repeated-source familiarity prevents a causal claim about
first-use speed. If the small cohort cannot support fair timing, report descriptive
review times and edits only. Do not count label-authoring time as model speed or
exclude download/wait time from end-to-end time without showing both values.

| Measure | Denominator/reporting rule | Decision use |
| --- | --- | --- |
| Useful highlights | Number accepted as useful with supported or explicitly uncertain actor/result and playable context; separate accepted-with-edits and rejected | Best-effort suggestions remain allowed. A useful uncertain highlight is not a confirmed wicket. |
| Missed/extra/duplicate moments | All independently observed reference episodes in fully reviewed processed sources; all returned proposals; separate unprocessed/failed/partial sources | Report counts per source/session/stratum and full source availability. No extrapolated full-library recall from this bounded sample. |
| Actor, role, outcome, credit and association | Separate claim-level supported, wrong, unsupported-certainty and abstained counts; report full declared claim opportunities and known-label subset | Unknown truth is not a correct model prediction; correct abstention is reported separately. Same-delivery false joins are visible even when actor and outcome words are separately correct. |
| Timing and presentation | Anchor uncertainty/error range, delivery and aftermath inclusion, lead-in availability/shortfall and bound edits | Separate temporal observation from padded convenience. No unsupported universal seconds threshold introduced. |
| Review effort and elapsed usefulness | Edits by field, active review seconds, time to first usable and each additional usable moment, media wait, exposure/order | Choose whether a simpler retained path is sufficient only with comparable evidence; otherwise descriptive/inconclusive. |
| Coverage/cost | Source/group counts, reviewed/available duration, bytes read/copied/retained, stage time/errors/retries and reuse; model/extraction attempts must remain zero in this audit | Replays and copies create no production completion credit or capacity qualification. |

The decision is evidence-based and conditional, not an arbitrary accuracy bar:

- If existing evidence and bounded corrections provide useful D1 answers, prioritize
  the correction/query/publication gap, without declaring the extraction problem
  solved for all long recordings.
- If a reference event is visible in the original but absent from retained evidence,
  record an observation-coverage gap; only then propose one appropriate additional
  sampling/localization route for later review.
- If the retained evidence supports the reference but output is wrong, distinguish
  interpretation from actor/event association. A general model change is not the
  default repair. If only playback bounds are poor, preserve semantic evidence.
- If source evidence itself is insufficient, preserve uncertainty. Another model's
  confidence is not a discriminator for off-camera truth.
- If a key positive/counterexample or comparable baseline is absent after the caps,
  the D1 decision is inconclusive; submit the missing-evidence receipt and a justified
  next scope. Do not keep searching until a convenient success appears.

Stop the affected work immediately for access/source-version mismatch, invalid
lineage, disclosure of heldout labels before baseline freeze, mutation of originals
or retained answers, production write target, unexpected inference/extraction,
review cap or resource/permission boundary. Preserve partial receipts. Missing
playback, uncertain timing or reviewer disagreement stops unsupported claims;
it need not invalidate unrelated verified cases. Any changed protocol/denominator
after observing results creates a new revision and explicitly exploratory result.

## Smallest retained-evidence-to-consumer path

Plan reuse before new implementation. The existing
[`Ledger._effective` and `list_events`](../../scripts/knowledge-index/cricket/ledger.py)
overlay correction fields before returning events, preserving dismissed and
superseded handling. The [operations runbook](../runbooks/cricket-highlights.md)
describes review/search, full-original playback and correction-aware exports.
Their exact deployed source/API/version must be mapped in B01/G3; the current
checkout does not by itself establish those UI/export modules or the deployed
canonical adapter. Do not rebuild a GUI to avoid resolving that dependency.

The smallest useful query set is: broad bowling; Adil bowling; Adil bowling with a
supported same-delivery dismissal and bowler credit; and run-outs during his bowling
as a distinct category. Return distinct originals with all matching event IDs,
observed and playback bounds, evidence, uncertainty, correction revision and coverage.
The current product's broad suggestion view may include unknown bowlers; label that
policy explicitly. It must not masquerade as a supported Adil-only query. Keep local
unverified proposals visibly separate from canonical published matches.

The planned path is exact retained evidence/reference -> original proposal and
effective correction -> supported action/outcome association -> stored query/readback
-> existing playback/review. For verified publication, reuse
[`cricket/openlabel.py`](../../scripts/knowledge-index/cricket/openlabel.py),
[`publication.py`](../../scripts/knowledge-index/cricket/publication.py), the
existing scene writer, pinned ASAM schema and independent
[`check_media_observations.py`](../../scripts/knowledge-index/check_media_observations.py).
Do not instantiate the publication adapter during planning: its initialization can
create operational tables. SQLite remains operational/correction state; PostgreSQL/
OpenLABEL is annotation authority; projections cannot become a second writer.

K cannot name a confirmed current production writer/service owner. G3 must resolve
the exact service/schema, authorized writer/access boundary, source/profile scope,
concurrency, migrations and independent readback ownership before implementation
or production use. I owns resolution, K reviews integration and G records decisions.
A disposable local DB can later test the existing adapter after authorization;
it does not resolve production ownership or qualify live cricket-2 completion.

| Design obligation carried forward | Planned verification and receipt; all pending |
| --- | --- |
| Exact retained inputs and time/geometry | Manifest references original preview bytes, uploaded-JPEG bytes/native frame IDs separately, source/profile/owner and clock/transform semantics. Preserve requested seek versus observed PTS uncertainty. Verify missing bytes fail explicitly; no recipe-only “reuse.” R06/S01/S02. |
| Corrections and filter membership | Local isolated copy: independently edit/clear actor, role, outcome and bounds; dismiss/undo/add, restart and rerun. Assert old-filter exit/new-filter entry, stable IDs, unmatched manual/reviewed retention and split/merge conflict handling. No writes to the authoritative ledger. R06/O06/S08. |
| Query-only retrieval | Disable analytical endpoints and extraction entry points; test warm/cold cache, missing projection/index, unknown concept and stale source. Query reads stored facts or reports gaps; zero decode/model/embedding/LLM calls. Normal client media playback is separate. R06/O08/S06. |
| Canonical bridge and native identity | Use actual native face IDs and existing binder, explicit producer conflicts, completed-source fencing and independent PostgreSQL readback. Preserve reviewed component/depiction geometry, captured versus depicted dates and collage exclusions. Pending native faces remain pending; never manufacture completion. R06/P03/P07/P08. |
| Lifecycle and recovery | Before/after manifest commit failures, reference/GC race, partial writes, backup/restore, source deletion/revocation and projection rebuild preserve current access/corrections and referenced inputs. Define pinned versus reusable/presentation retention; no source resurrection. R06/S04/S05. |
| Rule/raw-response changes | Pin immutable raw digest, original model subject and window/anchor lineage. App-rule-only reinterpretation retains compatible observations; changed inference input invalidates dependents. No raw replacement/recovery operation until D8's digest fencing is designed and verified. R06/O07. |

No physical schema, new action ontology or storage service is approved by this
logical path. If a required relationship cannot be represented faithfully by
existing interfaces, submit the minimal proposed vocabulary/binder extension to
K/G at G3/G4. Do not flatten an uncertain event link into a confident attribute.

## Operating assumptions, tracing and tuning obligations

The audit proposes no added model workers or accelerator use. Original playback
decodes normally at the client; it is not an analytical extraction experiment.
Use read-only existing originals and bounded private copies; no storage on the
DEGRADED still-fawn pool is selected. Coral ownership/runtime and AMD guest driver
gaps remain H1–H3; neither needs resolving to score existing saved evidence.
No feed change or Frigate interruption is needed by this proposed audit. Any later
route that requires one reopens H4/H5 with concrete impact and approval.

Preserve protected **4 Metal / 3 RTX / CPU 0** and scheduled peer reservations.
Freshness/ownership must be rechecked before any separately approved runtime work;
G1 snapshots are not capacity. No increment, worker count, batch or query/storage
SLO is invented here. G4 must declare numeric operational budgets for its selected
actual path from measured baseline and existing service contracts before testing;
an unmeasured budget blocks admission, not documentation drafting.

| Boundary | Planned actual-path evidence and safe control |
| --- | --- |
| Read/transfer/review | Correlate audit run, source-version digest and artifact reference; record bytes, elapsed read/playback wait, missing/stale/access failures and review coverage. Bound concurrent readers and copies in the approved investigation; one source playback/annotation per reviewer, no background scans. Cancellation retains completed labels with partial status. |
| Preparation/interpretation, if later selected | Reuse existing `cricket/telemetry.py` API where compatible, but verify spans on the actual caller. Queue wait, source fetch, decode/select, context assembly, cache hit/miss and interpretation need causal links; absent stages remain not executed, not zero-cost benchmark wins. No new inference in B01–B03. |
| Persistence/publication/readback | Carry run/job/attempt/profile and trace context through owned writer, manifest commit, outbox/retry and independent verify. Record errors, retries, reuse and verified-source keys; no verified counter on model success or local cache replay. |
| Projection/query/correction | Trace effective-revision lookup, predicate application, hydration, publication watermark and playback handoff. Measure query latency distribution from raw observations, bytes/rows scanned, freshness, retention bytes/source minute and rebuild/restore cost. Functional equality is separate from speed. |
| Diagnosis and later tuning | Match stage time/queue delay to CPU, memory, I/O, storage/network and peer utilization/saturation/errors before attributing a bottleneck. Expose bounded concurrency/batches/queues, backpressure, pause/drain and rollback at safe boundaries. Tuning changes produce versioned effective profiles; no restart-only tuning design. |

Before scaling any later selected stage, its owner must derive the highest safe
shared allowance from current reservations and measured demand, use the existing
bounded/repeat qualification process, and preserve incumbent service/recording
budgets. The offline `proceed=false` gate remains non-actuating. Neither an idle
Coral nor low CPU use licenses a trial; index tuning must reuse vectors if an
embedding consumer is eventually selected. This plan supplies no tuning result.

## Planned receipts and completion of the bounded scope

All R01–R07 below are **planned, not created**. Store private data under a new
run directory beside the existing acceptance archive; commit only aggregate
findings, artifact digests, version pins and limitations. Freeze manifests before
scoring; append new generations for amendments instead of overwriting evidence.

| Receipt | Contents and independent check |
| --- | --- |
| R01 lineage | Owner/source/version/access, exact original and retained artifact references/digests, actual producing profile, native IDs, saved answers, coverage and operational snapshot provenance. Verify all selected references before labels; no original-byte hash inferred from stat. |
| R02 split and protocol | Seed, complete candidate/exclusion/session groups, cohort IDs, source/minute/review caps, prior exposure, evaluator acknowledgments, rubric version and frozen baseline choice. Independent audit checks no session/derivative leakage. |
| R03 references | Both first-pass labels, watched intervals, unresolved facts, disagreements and separately versioned adjudication/user corrections. M's sign-off is scoped to examined evidence; unreviewed ranges never become negative truth. |
| R04 scoring | Immutable baseline outputs, one-to-one/ambiguous match ledger, every reference/proposal disposition, numerator/denominator and availability/unknown cells. Challenger recomputes aggregates from rows without editing annotations. |
| R05 operations | Media/read/review times, active versus waiting effort, task order/exposure, bytes, reuse, errors/stops; explicit zero model/extraction attempts. No synthetic production progress or causal speedup claim. |
| R06 consumer/design map | Outcome -> interface/invariant -> isolated test fixture -> expected query/readback/trace; later exact test results, failures/skips and independent receipt when authorized. Until then this is a test-design obligation, not a passing test report. |
| R07 decision | Useful answers supported, gap layer, missing cases, simplest justified next slice, rejected alternatives and owned revisits. G records the exact scope permitted next. |

The bounded audit can complete with an **inconclusive** semantic result if all
approved work is accounted for and the missing evidence is explicit. It cannot
close O01–O09 globally or declare cricket-2 live completion. A confirmed consumer
vertical slice still needs G3/G4 design, G5 implementation/semantic review, G6
specific admission and G7 independent deployed readback. Unperformed or blocked
checks stay open; historical 385-test evidence is reused only for its exact
PR #301 compatibility scope and is not rerun or relabeled here.

## Deferrals, reopening and submission

- **I / M:** rare D1 positives, invisible outcomes and semantic evaluator access:
  revisit when the bounded audit lacks a discriminating case; do not invent truth.
- **I / K / G:** actual canonical writer ownership, durable manifests, native faces,
  lifecycle/query integration: resolve at G3/G4 before their affected code or write
  path. Canonical storage uncertainty does not prevent private source annotation.
- **I:** new extraction, pose/tracking/temporal methods, residual VLM reasoning and
  hardware readiness: only after R07 identifies a supported residual subproblem;
  request one appropriate comparison, not a compulsory model tournament.
- **I with relevant owner:** Coral, still-fawn storage/driver repairs, Frigate feed
  or reassignment: H1–H6 remain open. No repair/service owner is assigned by a review
  role, and no interruption is authorized by this plan.
- **I / K:** optional columnar/embedding layouts and O10–O12: G1's consumer-triggered
  deferrals remain; source corrections and index rebuilds must reuse compatible
  observations/vectors when those consumers are selected.

Material changes to outcomes, source scope, baseline profile, reference rubric,
authority, operating limits or service dependencies require an impact review and
new exact-revision decision. The approved G1 files are preserved unchanged.
Submit this plan and its audit index to G and M/K for read-only review. Requested
advancement is **G3 architecture drafting only**, unless G separately names a
bounded read-only investigation and its limits. No evaluation, PR #301 change,
merge, model/extraction/device test, feed/service change or deployment is requested
implicitly by the submission.
