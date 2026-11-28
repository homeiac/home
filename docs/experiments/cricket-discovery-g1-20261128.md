# Cricket discovery G1: registered outcomes and evidence gaps

Date: 2026-11-28 (America/Los_Angeles). Issue: [#250](https://github.com/homeiac/home/issues/250).
Status: **resubmitted for G1 review; approval pending**. This is discovery
registration, not a G2 implementation plan or runtime authorization.

Later user amendment G1-F5 is covered by the dated
[hardware, readiness and integration record](cricket-discovery-hardware-20261128.md):
physical resources, current assignment/ownership, purpose-built runtime candidates,
service/feed alternatives and explicit interruption boundaries. This addition
postdates the initial `6903ad5d` F1–F4 submission. It grants no trial capacity.

The manager requested four revisions: traceable outcomes, a source-backed gap and
fixture inventory, accurate replay scope, and retained-output/query/lifecycle
obligations. This record addresses those revisions without changing PR #301 code,
running a model or extraction experiment, merging, or deploying anything.

## Provenance and authority

| Reference | Exact source and meaning |
| --- | --- |
| B1: inherited product | [Agreed behavior and PR acceptance examples](../plans/adil-cricket-highlights.md#agreed-behavior) at original baseline `c927165adc9705b6abc17b885ad878730bc5d6a5`; includes best-effort suggestions, ten-second lead-in, corrections and independent actor/role/outcome fields |
| B2: inherited shared requirements | PR #299 at the same baseline; [P01–P10](../plans/cricket-shared-workload-implementation.md), [media contract](../architecture/media-workload-contract.md), original implementation handoff and mentor constraints; includes native identities, canonical readback, research/challenge, protected resources and component/depiction scope |
| R1: original discovery and bounded implementation | [Research/challenge record](cricket-discovery-research-20261128.md), originally committed in [PR #301](https://github.com/homeiac/home/pull/301) at `d4e98561b0c58a001a5972aa545b24d6dd04f957`; E27 in that revision of `docs/plans/cricket-shared-workload-checklist.md` records the replay and tests |
| A1: later contract amendment | Published [PR #302](https://github.com/homeiac/home/pull/302), master `90c59ffa7bd051d3af4d24cc52fc57e725eccdcf`: [generic acceptance derivation](../methodology/distributed-ai-performance.md#derive-acceptance-from-the-analysis-outcome), [durable evidence/query design](../architecture/media-evidence-storage.md), [S01–S13 gates](../plans/shared-vision-evidence.md#durable-storage-and-query-acceptance) |
| A2: manager checkpoint | G1 changes requested against `d4e98561`; manager chat `01a22334-71a9-75b1-a461-a7f40301aa39`, record designated `docs/reviews/cricket-discovery-g1-20261128.md` on its separate branch. Only discovery revision and read-only existing-evidence inspection/playback authorized. That review file is not part of this submission. |
| A3: later user hardware/integration amendment | G1-F5 requests physical hardware including Coral, stage/runtime compatibility, existing-service/feed reuse and concrete ownership/interruption requirements. User confirms Coral physically on piglet USB; this confirms location, not availability or permission to change services. See linked F5 receipts and H1–H6. |

The outcome IDs below are newly registered stable references to existing requirements
or explicitly marked later additions. Registration does not imply verification.
The original implementation was authorized before G1; its existence does not pass
G1 or any future gate. Current contracts are design/acceptance requirements, not
claims that the proposed evidence registry, query projections or admission actuator
are deployed. No generic worked example mandates a pose, tracking or audio pipeline.

## Owners and evaluation responsibility

| Code | Accountable scope and coordination |
| --- | --- |
| I | This Adil cricket implementation chat, branch `codex/cricket-highlight-discovery` for PR #301 and `codex/cricket-discovery-g1` for this submission. Sole implementation owner; owns fixture custody, proposed evaluator assignments, measurements, gaps and resubmission. No current runtime actuation. |
| M | Historical cricket mentor, `01a21e26-bfbf-7522-acd5-513faf00800f`: domain/context and review. Has acknowledged implementation handoff; no competing runtime work. |
| K | Knowledge Index reviewer, `01a1f08c-ca6b-7f90-b7cc-f25aed8a9262`: shared identity, correction, reuse and publication review. Review does not transfer canonical service ownership. |
| G | Manager, architecture and playbook owner, `01a22334-71a9-75b1-a461-a7f40301aa39`: gate decisions and contract reconciliation. |

I owns each evaluation until an explicit handoff. M/K are requested reviewers, not
implicitly assigned annotation or service delivery work. G2 must name the actual
annotator and independent scorer/reviewer, record conflicts and unresolved labels,
and freeze their rubric before candidate scoring. User correction is authoritative
where supplied; the user is not obliged to create the evaluation corpus. A model's
answer and agreement between models are not independent ground truth.

## Registered outcome and acceptance matrix

Each row's `P`, `C` and `U` suffix is a stable positive, counterexample and
unknown/partial acceptance case, respectively (for example `CRK-O04-C`). These
are expected behaviors to bind to reviewed fixtures, not claims that an existing
private clip has that truth. All rows are owned by I; reviewer roles are explicit.

| ID / provenance / useful answer | P: expected positive | C: expected exclusion or distinct result | U: expected unknown/partial | Evidence and verification / current state / reviewer |
| --- | --- | --- | --- | --- |
| CRK-O01 / B1 PR4, B2 / Find batting versus bowling, including Adil | Featured batter labeled Adil through the owner/album rule; Adil bowling only with independent identity support. Return role, actor and provenance separately. | Non-striker, wicketkeeper, another bowler or a person depicted on a carrier image must not inherit the featured batter's identity/action. A track is not a native face. | Helmeted/distant bowler may have known role and unknown actor; preserve broad bowling discovery. A photo may support posture, never a delivery result. | Full-source participant/role annotation plus rule/identity tests, native-ID readback when published. Existing rule and synthetic coverage; local semantic quality pending. M/K. |
| CRK-O02 / B1 PR6 / Find Adil batting fours and sixes | Supported boundary linked to his batting delivery, with four/six or boundary-unclear and evidence. | “Go for six,” previous-ball commentary, partner's boundary or merely stopping running cannot prove this delivery's runs. | Ball off camera or missing aftermath leaves value/outcome unknown or a labeled suggestion; unknown is not zero. | Annotate outcome observability and delivery link independently of model output; score confusion and unsupported certainty. No real-library scoring yet. M. |
| CRK-O03 / B1 PR6 / Find Adil getting out | Supported dismissal identifies Adil as dismissed batter on that delivery. | Failed appeal, attempted run-out, partner out or Adil taking a catch do not match Adil-out. | Dismissal may be suggested while participant/method remains unresolved; no confirmed claim from absent aftermath. | Reviewed action/outcome/participant links and correction membership cases; semantic labels pending. M. |
| CRK-O04 / B1 PR6, B2 / Find wickets while Adil bowls, with credit | Same supported delivery has Adil as bowler and supported bowler-credited dismissal. | Run-out during his bowling remains a separate result without bowler credit; another bowler or unrelated later wicket cannot match. | Known dismissal but uncertain delivery, actor or credit remains explicitly unlinked/unknown, eligible for labeled review. | Same-delivery discriminator D1 below; role, identity, dismissal and credit scored separately. Primary next semantic question, unanswered. M/K. |
| CRK-O05 / B1 PR5–6 / Play each moment in a long recording | Distinct observed deliveries, editable start `max(0, runup_start - 10)`, supported aftermath, and full original. Short clips may already suffice. | Overlapping padded windows are not duplicate deliveries or proof of event boundaries; silence/low motion cannot exclude a window. | Truncated run-up or release-only timing is approximate; B1's configurable 15-second release fallback remains labeled. Clip bounds stay within source duration. | Full-recording anchors and usable playback review; score observed timing separately from padding, misses and boundary edits. Eight-frame coverage is not recall. Pending semantic/boundary evaluation. M. |
| CRK-O06 / B1 PR1–3, PR7 / Correct, dismiss, add and undo | Actor, role, outcome and timing change independently; explicit clear, added moment, dismissal and undo persist through restart/rerun. Changed fields enter new filters and leave old ones. | Rerun must not erase reviewed values, migrate corrections across ambiguous split/merge, resurrect dismissal or change identity solely because padding moved. | Conflicting revisions or ambiguous remapping preserve reviewed event IDs and expose conflict; publication lag is visible. | Existing ledger/reconciliation/GUI paths and isolated revision/query tests; full selected-route/live publication journey pending. A1 makes effective predicate membership explicit; it is not satisfied by display hydration alone. M/K. |
| CRK-O07 / B1 originals, B2 reuse/publication; A1 exact-artifact lifecycle clarification / Reuse evidence without losing provenance | Context/rule changes reuse compatible pixels and retained raw answers, refresh dependent interpretations and preserve original model subject/native IDs. Publish through owned PostgreSQL/OpenLABEL writer and independent readback. | Local cache hit, legacy cricket-v1 complete job, schema-valid JSON or native ID lookalike cannot count as cricket-2 completion. No second canonical SQLite store or silent producer overwrite. | Unverified source/profile, missing bytes, pending native faces or producer conflict remain explicit; old stat fingerprint is not a content-byte digest. | PR #301 compatibility tests and E27 preparation evidence below; S01/S02/S04 and P03/P07/P08 remain open for durable shared/live path. K. |
| CRK-O08 / A1 S06–S08, extending B1 corrected search / Query stored actions and coverage | “All bowling videos” returns distinct originals and all matching stored moments; “Adil bowling with a wicket” adds current identity and same-delivery outcome predicates. Return evidence/status and coverage scope. | Query-time cache miss or missing index must not launch decode, recognition, embedding or LLM work. An unknown bowler stays in broad bowling but not a supported Adil-only result. | Distinguish valid-negative, partial, unprocessed, failed, stale and unsupported concept; unverified proposals remain a separately labeled view. | Consumer-path tests with analytical endpoints disabled, cold cache/missing index, correction membership and canonical generation readback. Not yet implemented/verified as shared query contract. Normal playback decoding allowed. K. |
| CRK-O09 / B2 operations, A1 selected-path lifecycle/observability detail / Deliver safely and explain cost | Correlated attempts link source/profile, reuse, processing, persistence, verification and queries; protect peer reservations and corrections during recovery. | Replays/retries/cache hits are not fresh production gain; a passing unit suite does not qualify capacity or a missing publication bridge. | Unmeasured resource/SLO/trace coverage is a named gap, never headroom. | Actual-path traces and failure/recovery receipts, current peer inventory, bounded controls and existing admission gates. Documentation only for next stage; protected 4 Metal / 3 RTX / CPU 0 unchanged. K/G. |

Later domain analyses are registered without silently expanding the first highlights
slice. A1's design supplies their semantics; inclusion in an implemented stage needs
G2 scope and prerequisites, not an assumption that every example is mandatory.

| ID / later source / proposed answer | Positive / counterexample / unknown expectations | Evidence, owner and revisit |
| --- | --- | --- |
| CRK-O10 / A1 S07 / Leg/off/straight batting direction with known runs | Batter/field-relative direction and same-delivery runs; image-left or another delivery's score is a counterexample; unknown handedness/trajectory remains unknown. | I with M/K review; D6. Revisit when this filter is selected, with handedness/camera-reversal fixtures and scoring-scope evidence. Not inferred from a pose alone. |
| CRK-O11 / A1 S11 / Adil fishing and getting out | Versioned contextual technique judgment and same-delivery Adil dismissal; justified reach, ordinary off-side shot, another batter out or unrelated wicket must not match; occluded ball/context means abstain. | I with M/G review; D6. Revisit when a coaching rubric, sufficient evidence and consumer scope are agreed. Reaching is an observation, “should leave” is a judgment, and linked events do not prove causation. |
| CRK-O12 / A1 S12–S13 / Cheering or tone around a highlight | Stored sound spans or rubric-versioned tone linked to the event; music, gain, clipping, later cheers or visible-player proximity cannot establish event/speaker identity; silence, absent and unanalyzed audio differ. | I with K/G review; D6. Revisit with selected audio outcome, source-clock mapping, overlap/duration rubric and ownership. Existing transcript reactions alone do not supply these fields. |

No arbitrary accuracy percentage is introduced. B1 explicitly permits best-effort
suggestions without a fixed accuracy threshold. Unsupported identity/outcome claims,
loss of corrections and incorrect scope are correctness failures to expose and fix.
For candidate comparison, retain all declared cases, unknowns and failures; report
accepted/missed moments, wrong attribution, bounds usability, review edits/seconds,
time to first usable highlight and resource/storage cost. G2 must propose the
decision rule, evaluator and any justified temporal tolerance or operating budgets
before scoring. G1 registers questions and evidence gaps, not a numerical winner.

## Existing evidence inventory and private fixture registration

Read-only registration inspected existing JSON and a local SQLite snapshot. It ran
zero model calls, zero extraction/decode calls and made zero runtime mutations.
Copying retained bytes for private fixture custody is not new extraction. These
counts describe that saved corpus, not fresh production activity or semantic truth.

| Evidence ID | Source and aggregate finding | What it can and cannot establish |
| --- | --- | --- |
| E1 | 2026-11-28 read-only album receipt: 1,500 originals, 633 videos and 867 photos, zero duplicate originals, matching owner | Verifies scope at capture; not semantic coverage. Private `cricket-discovery-album-20261128.json`. |
| E2 | Same-day live state receipt: 1,500 cricket-v1 complete jobs, 326 suggested and 4 corrected events, 4 correction revisions; inspected GUI release lacked `cricket/openlabel.py` | Historical deployed scope and integration gap; neither accuracy nor canonical completion. Private `cricket-discovery-state-20261128.json`. No new live check during G1. |
| E3 | Local saved corpus: 1,500 prepared sources, 1,861 windows, 89 sources with multiple windows, 3 sources reporting missing frames. Video duration bins: 541 under 30 s, 36 from 30 to under 60 s, 56 at least 60 s | Availability/discovery strata only; duration bins are descriptive, not delivery or quality cutoffs. No observed-PTS field in window records; requested positions are not verified PTS. |
| E4 | Video audio states across those source records: 168 speech, 381 no speech, 80 uncertain speech, 3 no audio, 1 unavailable | Reuse existing audio and include silent/failed cases; classifications have not been manually verified. No-speech is not no-action. |
| E5 | 63 retained historical answer files contain 64 proposal rows across repeated configurations: 21 batting, 17 bowling, 26 other; 51 unknown outcome, 13 other; 47 unresolved identity, 14 album-rule, 3 visual-reference suggestions. All 64 approximate timing; zero non-null `delivery_start` | Candidate review evidence, not unique events, accuracy or all-library output. No four/six/dismissal truth follows from this subset. Its source/session crosswalk needs verification before evaluation. |
| E6 | Local ledger snapshot has 1,500 assets/jobs but zero events, proposals and revisions | It cannot stand in for E2's live corrected ledger or provide correction-ground-truth labels. Use verified copies with explicit provenance when that work is authorized. |
| E7 | PR #301 E27: 16-source preparation replay (14 videos, 2 photos), 16 validated legacy bases, context edits/removals refresh dependent input while preserving pixels; 0 decode, 0 model, 0 production; 0.687 s replay time | Reuse behavior only. Accepted/missed moments, wrong attribution, usable bounds and review seconds are null. Elapsed replay time is not time to usable highlight. |
| E8 | PR #301 at `d4e98561`: full pinned-schema/disposable-PG suite 385 tests + 61 subtests, zero skips; mentor/K independent scoped reviews | Synthetic and local integration compatibility, including downstream-worker original-subject/anchor reuse. Not the E7 real-source semantic replay, deployed bridge or independent live readback. Entire agent review did not run because org credits were exhausted. |

Private registration root (not in Git):
`~/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-28/g1-registration/`.

- `aggregate.json`: SHA-256 `30385c354318e7d1ab05534029321eb990a44f7cc1a7a9db56e06ef4b8d6a010`.
- `artifact-inventory.json`: per-source existing evidence path/digest, source-version
  kind, duration, window/frame availability and audio states; SHA-256
  `2607ffe788f4b8bf36a0a052c84026cebfaa061d194d6486242691c5e9fa7a90`.
- `historical-answers.json`: saved answer paths/digests and proposal counts;
  SHA-256 `1d5e935b7c3fe5ea067601fc4ab551133dd94fce1a62679d2d5f34f1308c1d69`.
  Paths outside the archive remain references, not a complete retained answer backup.
- `fixture-reference.json`: **CRK-FX-DEV-01**, SHA-256
  `92447015d1c703b816319754c907bf7928128ba37ed30cc046805d1603cfe383`;
  exact existing 16-source E7 membership and evidence digests, with copies of those
  prepared JSON payloads (including selected frame bytes) in `fixture-evidence/`.
  This is a development/reuse fixture, not an untouched semantic holdout.
- Original E7 `reuse-pilot/inputs.json` SHA-256:
  `3b079bc7b53b7b091d58bc94aec282fa0c63f605e38e985431bd1c505cf47139`.
  Private inventory scripts are retained with the registration for audit. Payload
  digests identify saved artifacts; legacy stat fingerprints do not hash originals.

Expected semantic labels in CRK-FX-DEV-01 remain null. Its membership is frozen,
not its semantics. **CRK-FX-HOLD-01 is a reserved, unpopulated fixture ID**, owned
by I. Before evaluation, verify source/session separation from development,
reference portraits and historical tuning; tag actual ordinary deliveries,
helmets, pans/cuts, multiple players/deliveries, off-camera results and rejected
windows by full-recording review. Missing strata stay coverage gaps. The count
12–16 in the original research was a bounded proposal, not an approved denominator
or proof that those semantic strata are present. No holdout score may be reported
until membership, truth/unknown labels, evaluator and rubric are frozen.

## Aggregate gaps, discriminators and deferral triggers

**D1 is the next semantic discriminator:** can existing evidence support the
same-delivery conjunction “Adil bowls and takes a credited wicket,” distinguish
run-out/other bowler/unrelated later wicket, and return usable bounds? Evaluate
role, actor, event linkage, credit and bounds separately. If the source itself
cannot establish credit, the expected answer is uncertainty, not a forced label.
This deliberately tests the original requested outcome; it selects no model.

| Gap / linked outcomes | Source-backed reason | Discriminating evidence / dependency | Accountable owner and explicit revisit |
| --- | --- | --- | --- |
| D1 semantics and event linkage / O01–O05 | E5 lacks release anchors and supported requested outcome examples; E7 has null quality metrics. Source code's broad windows can contain several deliveries. | Blind full-recording event/participant/outcome labels versus saved proposals, including rejected windows; classify failures as absent observation, interpretation, association or presentation. First verify E5's source crosswalk and obtain lawful original playback. | I; M review requested. G2 must define the bounded audit; execute only after the later required approval. No new model is justified merely by absent labels. |
| D2 localization route / O05 | Eight samples per 30-second window in R1; E3 has 89 multiwindow sources. Sparse coverage may miss motion; actual misses unmeasured. | After D1 labels: short whole-clip baseline and retained sparse baseline; compare one justified temporal route only if observed misses/boundary-edit burden require it. Separate silent, pan/cut, truncated and multi-delivery errors. | I. Revisit after approved reviewed baseline and route readiness; tracking only for demonstrated association errors. ActionFormer remains deferred until simpler-route misses, feature compatibility and bounded memory readiness justify admission. |
| D3 correction and canonical bridge / O06–O08 | E2 live GUI lacks adapter; E6 local snapshot has no corrections; P03/P07/P08 open. | Verified corrected-ledger copy, native identity completion, conflict handling, canonical publication and independent readback; exercise effective filter entry/exit and ambiguous split/merge. | I, K review. Revisit in G2 dependency plan, then before any publication/deployment claim. A local schema test cannot close it. |
| D4 durable time/evidence and queries / O07–O08 | E3 has replaceable preparation JSON/seek positions; A1 identifies different preview versus uploaded JPEG bytes and missing durable registry. | Exact-input/native-ID lineage, observed PTS/time mapping, current-access reads, selected manifest lifecycle and consumer-path zero-analysis tests. No new database authority. | I, K/G review. Resolve integration/service ownership in G2 before schema or migration design. Keep S01/S02/S04/S06/S08 open. |
| D5 evaluation and operating contract / O09 | E7/E8 do not measure semantic effort, query latency/storage or real-path telemetry; historical 4/3/0 is not headroom. | Name annotator and independent scorer; freeze denominators/uncertainty policy. Define stage budgets, traces, peer observations, drain/recovery and rollback before execution. | I; G reviews gate, K coordinates shared consumers. Revisit at G2 plan and again before any runtime admission; no hardware trial authorized now. |
| D6 later domain analyses / O10–O12 | A1 adds direction/technique/audio query examples; original B1 requested highlights, not a measured coaching or cheering system. | Consumer scope, rubric/units/reference frame, retained sufficient evidence, same-event joins and applicable S07/S11–S13 fixtures. | I carries deferral, M/K/G review as relevant. Revisit when selected into a bounded stage or an existing highlight cannot be answered without that evidence. These are not universal prerequisites. |
| D7 optional representations / O07–O09 | No selected pose/trajectory or semantic-similarity consumer yet; A1 permits physical-layout measurement and conditional projections. | Versioned skeleton/coordinate adapters if pose selected; Parquet/DuckDB equivalence if a consumer needs export; compatible embedding space, encoding versus ingestion/index/retrieval only if similarity needed. | I, K/G review. Revisit on selected consumer need/volume/query evidence; no pgvector/index/model tournament now. Index tuning must reuse vectors. |
| D8 raw-answer recovery / O07 | Mentor's final PR #301 review notes derived interpretations do not bind a replaceable raw-answer digest; current operation assumes immutable originals. | An explicit replacement/recovery path must bind or invalidate derived output by raw-response digest and preserve original context/anchor lineage. | I. Revisit before introducing any raw-answer replacement or accepting repaired partial caches; no silent replacement in the interim. |
| D9 physical readiness and integration / O07–O09, A3 | F5 finds stale Coral/Frigate/node inventory, duplicate USB config, guest AMD driver gap and DEGRADED still-fawn pool; incumbent allocations remain protected. | Source-backed physical deduplication, runtime/model compatibility, same-source service/feed mapping, actual ownership and bounded interruption/rollback requirements. | I; K/G review, incumbent service/repair owners to be acknowledged before action. H1–H6 register triggers. No model/device test, repair or service change under G1. |

## Retained outputs, consumer queries and lifecycle mapping

The historical selected slice is PR #301's local preparation/context/reaction
compatibility adapter. No new extractor is selected here. The table derives the
obligations of that slice and its prospective consumer boundary from A1; full
schemas, storage layouts and scaling benchmarks belong to later approved work.

| Selected output or boundary | Consumer question and allowed operation | Retention, invalidation and failure contract | Observability / unresolved owner record |
| --- | --- | --- | --- |
| Prepared frames + source/profile manifest | Review frames around a delivery and reuse exact inputs. Read permitted retained bytes; do not regenerate during ordinary action search. | A1 reusable/pinned class when referenced by results/fixtures/native bindings; preview sheets separately evictable. Preserve orientation, observed-versus-requested time, access scope and distinct upload digest/native frame IDs. Source/profile changes invalidate dependents, text-only changes do not. Current local JSON is not a durable manifest service. | Record source read, decode/selection where performed, write/verify, reuse/missing inputs and bytes by class. D4: I/K must locate approved writer/storage/backup/GC ownership in G2. |
| Existing audio/transcript + context overlay | Use timed utterances as outcome suggestions linked to compatible episodes; read existing results. Speaker identity is separate from visible actor. | Context removal refreshes the analysis key. Preserve original audio/clock/provenance for selected retained analyses; absent, failed, silent and unknown differ. No retranscription because story/rule changed. Current replay does not verify original audio-byte retention or synchronization. | Log assembly/key lineage and clock/coverage gaps, never raw private text in shared metrics. D1/D4: I defines which existing artifacts suffice; K reviews mappings. |
| Original raw model response + derived interpretation | Reinterpret compatible saved answers under a new app rule without changing original model subject, window context or anchor chain. | Immutable raw response, effective analysis/profile/rule versions and correction precedence. New actual inference inputs fence dependent answers; changed app-rule identities do not relabel visual-reference evidence. Incomplete caches must preserve/fence original context. D8 recovery gap stays open. | Distinguish cache/reinterpretation/new inference and rejection reason; preserve per-window digest and attempt provenance. E8 verifies synthetic compatibility, not full actual-path trace coverage. I. |
| Local proposal/event + correction revision | Show likely highlights, edit each field, dismiss/undo, play original or exported interval. Query effective fields under owner scope. | Keep SQLite operational revisions, stable IDs and unverified proposal status; backup/restore and conflict handling required. Observed event interval differs from padded playback. Reviewed geometry and physical/depicted scope prevent carrier-action/date inheritance. | Reconciliation conflicts, revision lag, withheld/dismissed state and readback receipt are observable. D3: I/K must prove canonical adapter plus native completion on the real path. |
| Canonical scene and typed action/query projection (required future integration, not implemented by PR #301) | Stored broad bowling or Adil + role + supported same-delivery outcome, distinct originals/all intervals. Current-access, correction-aware joins only; no analytical inference on query miss. | PostgreSQL/OpenLABEL writer remains authority; controlled vocabulary and producer conflict rules retained. Projection rebuilds reuse evidence and corrections; source deletion/revocation/tombstones prevent resurrection, including historical snapshots. Missing index is explicit gap. Parquet/pgvector remain optional projections. | Correlate persist/verify/projection/query spans, watermark, latency, bytes/rows scanned, failures and rebuild costs. D3–D5: I proposes actual consumer test and budgets in G2; K/G review unresolved service/schema boundaries. |

The planning acceptance must include crash-before/after-manifest publication,
reference-versus-GC races, restore, deletion/access revocation, version change and
dependent-only invalidation for whatever stage is actually selected. Exact pinned
fixture bytes in this private archive do not verify those production lifecycle
protocols. No per-joint schema or dense pose payload is required without a selected
pose consumer. Retain component polygons, geometry-verified depicts relationships,
separate captured/depicted dates/places and collage chronology exclusion when
joining shared evidence; these are inherited B2 safeguards, not new cricket labels.

## Research/challenge reconciliation and next checkpoint

R1 records the distinct outcome researcher and independent challenger, their
primary sources, and the implementation owner's dispositions. The challenger's
original framing preceded receipt of the researcher's decomposition. Separate raw
agent reports remain in chat history, not independently frozen research artifacts;
the committed R1 synthesis is the authoritative decision record, not a verbatim
transcript. No new literature selection claim is made by this G1 revision.

Accepted challenges changed the design: retain whole short clips as a baseline,
separate observed anchors from padded playback, avoid a mandatory detector/pose/
tracker chain, investigate purpose-built temporal methods, and keep reaction,
identity and result claims independent. Literature-only selection was rejected;
ActionFormer was deferred for unverified feature/device readiness, not empirically
defeated. Temporal winner, full-library recall and supported event credit remain
open. No GPU/CPU-first framing or equal-family tournament was selected.

For this resubmission, the existing independent challenger reviewed R1 and A1
read-only. Its same-delivery wicket/run-out/other-bowler counterexample changed the
next question into D1, and its coverage/PTS concerns are registered in O08/D4.
Its suggested later direction/technique/audio deferrals are registered in O10–O12
with triggers rather than dropped or imposed as an obligatory pipeline.

I independently propose the next stage as **drafting G2's bounded evidence and
evaluation plan**, contingent on G approving G1. Its first deliverable should
specify the D1 baseline audit and fixture/evaluator protocol, plus the smallest
retained-output-to-consumer path that can answer it. Prerequisites are verified
artifact/source crosswalk and original playback access, source/session-separated
holdout design, named evaluation roles, explicit uncertainty/coverage semantics,
and D3/D4 integration ownership. G2 should distinguish source evidence missing
from interpretation/association/presentation errors before choosing a temporal
method or scheduling new work.

G1 approval would permit drafting that plan only. Models, decode experiments,
implementation, merge, resource trials and deployment each remain outside this
submission's authorization. PR #301 remains preserved, unmerged and undeployed;
its semantic/localization, canonical/live and capacity gates remain open.
