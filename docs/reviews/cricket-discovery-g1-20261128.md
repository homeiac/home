# Cricket discovery checkpoint review

Date: 2026-11-28 (America/Los_Angeles).
Initial decision: **G1 changes requested** (superseded by the scoped approval below).
No approval of a new implementation, model,
merge, deployment or capacity trial is granted by this review.
Decision recorded: 2026-11-28 10:42 PST (18:42 UTC), by the manager named below.

## Submission and review basis

The [audit input index](cricket-discovery-g1-20261128-inputs.md) preserves the
original handoff, later amendments and immutable artifact references separately
from this verdict for reproducible fresh-agent review.

- Work item: [#250](https://github.com/homeiac/home/issues/250); draft [PR #301](https://github.com/homeiac/home/pull/301).
- Exact submission: `d4e98561b0c58a001a5972aa545b24d6dd04f957`.
- [Research/discovery record](https://github.com/homeiac/home/blob/d4e98561b0c58a001a5972aa545b24d6dd04f957/docs/experiments/cricket-discovery-research-20261128.md).
- [Implementation/pilot receipt E27](https://github.com/homeiac/home/blob/d4e98561b0c58a001a5972aa545b24d6dd04f957/docs/plans/cricket-shared-workload-checklist.md#e27--discovery-reuse-slice-and-independent-review-2026-11-28).
- Original research baseline: `c927165adc9705b6abc17b885ad878730bc5d6a5` (PR #299).
- Current published playbook: `90c59ffa7bd051d3af4d24cc52fc57e725eccdcf` (PR #302).
- Manager: playbook/architecture chat `01a22334-71a9-75b1-a461-a7f40301aa39`.
- Implementation owner: cricket chat `01a2234f-7b69-78a1-99cd-3e11a4b32789`.
- Independent fresh-context reviewer: `cricket_discovery_gate_audit`; no inherited chat, edits, runtime tests or messages to other chats.

The original handoff requested useful correctable Adil batting/bowling moments,
scoring/dismissal distinctions, long-video localization, pre-roll/aftermath, scoped
identity, durable corrections and evidence reuse. It expressly authorized research,
a bounded pilot and useful implementation under the then-current playbook. The
later sequential manager checkpoints and expanded typed audio/action query examples
were not requirements communicated before that work. Review against both baselines
without inventing a historical approval violation.

The reviewer received the original handoff verbatim, exact revision references and
the user's checkpoint request, with no expected verdict or prior review conclusions.
The manager separately read the source and requested an artifact/status response.
The owner confirmed a clean checkout and no new work, acknowledged missing outcome
registration/evaluation details, and proposed registration plus a reviewed existing-
route baseline as its next stage. This response is corroboration, not a substitute
for the reviewer's independent assessment.

## Findings and required revisions

| Finding | Evidence and consequence | Required revision |
| --- | --- | --- |
| G1-F1: outcomes lack a traceable acceptance register | Research lines 35–42 list questions; 139–176 list cohort conditions and metrics without expected results/exclusions per outcome. Original playbook already required acceptance examples; the newer full matrix adds detail. | Register stable outcome IDs, user scope/requirement source, inherited acceptance cases, positive/counterexample/unknown expectations, evidence/verification method and owner. Separate original requirements from later amendments and future ideas. |
| G1-F2: next semantic decision is insufficiently grounded | Research lines 134–160 propose one justified temporal comparison but do not identify which reviewed source gaps select that comparison. Lines 168–176 name metrics but leave evaluation rules open. | Provide a private-fixture reference and aggregate source-backed gap inventory; name the next question, discriminator, evaluation owner/dependencies and owned deferrals. Do not claim a winning model or invent an accuracy threshold. Detailed execution settings belong in the next approved plan. |
| G1-F3: proposed pilot and completed replay need explicit reconciliation | Research lines 145–149 call the proposed replay semantic; `discovery_replay.py` exercises preparation/cache inputs, not the real-library interpretation/reaction path. E27 correctly reports semantic metrics null. | Mark preparation/cache verification complete for its bounded scope; mark representative interpretation/reaction and human semantic comparison pending. Link synthetic downstream-worker regressions separately. No false accuracy claim is alleged. |
| G1-F4: current lifecycle/query expectations need a mapping | Research lines 183–197 preserve authority but do not map retained outputs, consumer queries, lifecycle ownership and observable boundaries. Current playbook lines 54–62 make these first-class. | Map selected-stage obligations to existing contracts, identify unresolved storage/query/operating questions and owners, and carry them into plan/design acceptance. Full physical schemas and measured scaling are not prerequisites to discovery approval. |
| G1-F5: hardware inventory required by user amendment | The user explicitly adds discovery of available hardware, including still-fawn's Coral TPU. Existing recorded allocation and an ActionFormer memory concern are not a fleet inventory. | Submit a dated physical-resource/ownership inventory and stage/runtime compatibility map, reconcile source inventory with read-only observations, and register unknown readiness with owners. No device-opening probe, allocation change or benchmark is authorized by this amendment. |

Prioritize these as discovery handoff defects, not evidence that the local
compatibility patch is incorrect. The paper finds sparse-frame motion coverage
explicitly (lines 53–56) and researches pose, temporal methods and scene cuts.
Do not claim it failed to notice frame extraction. It has not yet turned that
finding into a fully registered source-backed next decision.

## Evidence accepted and gates still open

Accept the paper's useful source investigation, purpose-built method survey and
research/challenge reconciliation as preliminary discovery evidence. Preserve the
bounded cache/reaction code and its reported local tests/reuse receipts. The sixteen
sources prove cache/rebinding behavior, not highlight accuracy, localization quality
or representative semantic coverage. No tests or model experiments were rerun for
this manager review.

Temporal selection, semantic holdout comparison, rejected-window audits, measured
review effort and live canonical readback are explicitly deferred, not secretly
completed. Conditional tracking, embeddings and ActionFormer are not mandatory
stages. Deferrals need owned triggers; discovery approval does not require every
candidate to be implemented or benchmarked.

## Permitted next work and resubmission

The manager permits discovery-document/outcome-register revisions and read-only
inspection of existing evidence and resource metadata to close G1-F1–F5. Preserve the independent proposal;
no preferred model, extractor or hardware route is prescribed. Do not begin new
implementation, inference/extraction experiments, merge or deployment under this
decision. Normal reading/playback for source review is not a new inference trial.

Submit an exact revised artifact commit/digest, registered outcome matrix, linked
source-gap/evaluator evidence, clarified pilot scope and owner/revisit records.
Include the dated hardware inventory and feasibility/readiness map requested in F5.
The manager will arrange re-review and record a new decision. Approval would permit
drafting the bounded plan (G2), not architecture/design completion, model selection
or live admission. PR #301 remains a separate draft with its own integration review;
its existing code is preserved and is not retroactively unauthorized.

Communication receipt: the manager sent G1-F1–F4 and this limited revision scope
to the implementation chat. Its response states that it is revising G1 records
against PR #302 using read-only evidence inspection and leaving PR #301 code
unchanged. This acknowledgment is not approval of the forthcoming resubmission.
The later hardware-inventory amendment G1-F5 was also sent to the implementation
owner as discovery-only work, with the existing Coral passthrough restriction and
no benchmark/runtime mutation permission.

### F5 follow-up: incumbent-service integration

The user asked whether Frigate owns Coral and whether reuse would require stopping
Frigate or supplying a feed. The manager performed only Kubernetes metadata,
live-config parsing and a local read-only stats request; no accelerator device was
opened and no service was changed. The running pod
`frigate-5948c9b5b4-6qvln` was on `k3s-vm-pumped-piglet-gpu`. Its live config used
`detectors.cpu.type=cpu` with four threads, and stats reported the CPU detector.
The pod reserved one NVIDIA GPU and face recognition was enabled; these fields
do not establish GPU utilization or every execution path. Frigate was not configured
to use Coral. This contradicts the repository summary describing ONNX detection;
inventory must prefer dated live receipts and retain the discrepancy.

A pod-spec metadata filter found no still-fawn pods with host `/dev` paths or
Coral/TPU resource keys. This is not proof that guest processes are absent or the
TPU is available. Subsequent implementation-owner metadata reports USB assignments
in both VM108 and VM105 configs, but device enumeration only on pumped-piglet and
VM105. The user then explicitly verified physical attachment to pumped-piglet USB.
This supersedes the still-fawn location assumption; duplicate configuration does
not establish active ownership or readiness. The implementation owner received these findings and the
requirement to research service/feed compatibility and integration cost. No Frigate
shutdown is justified solely by its historical Coral use. Any actual interruption,
feed change or reassignment requires explicit scoped approval and rollback.

Reopen this decision if source scope, requested outcomes, evidence provenance or
the proposed next-stage boundary changes. Preserve original review findings and
record superseding decisions rather than rewriting this checkpoint as approved.

## Resubmission decision: G1 approved for G2 drafting

Decision recorded: 2026-11-28 10:56 PST (18:56 UTC). Manager: the playbook/architecture
owner identified above. Exact approved submission:
`e946409d1896b65c59a6a55b5c150fc936fa7131`, branch `codex/cricket-discovery-g1`.
Review contract: `298f4fb6e8a9375f7a0245279bbf48baa28206f3`; published shared
architecture baseline remains `90c59ffa7bd051d3af4d24cc52fc57e725eccdcf`.
This supersedes the initial G1 decision for discovery completeness only.

Authoritative submitted artifacts at that exact revision:

- [Outcome registration](https://github.com/homeiac/home/blob/e946409d1896b65c59a6a55b5c150fc936fa7131/docs/experiments/cricket-discovery-g1-20261128.md).
- [Research and replay clarification](https://github.com/homeiac/home/blob/e946409d1896b65c59a6a55b5c150fc936fa7131/docs/experiments/cricket-discovery-research-20261128.md).
- [Hardware and integration inventory](https://github.com/homeiac/home/blob/e946409d1896b65c59a6a55b5c150fc936fa7131/docs/experiments/cricket-discovery-hardware-20261128.md).

The independent reviewer `cricket_discovery_gate_audit` re-read all three artifacts
against the checkpoint contract and recommended approval with no remaining discovery
blocker. The manager concurs. The manager verified the three document hashes,
fixture-reference and hardware-manifest digests, all 23 hardware file hashes and
all 16 pinned fixture payload hashes. The reviewer independently verified the four
registration-artifact digests, hardware manifest and its 23 entries. Hash integrity
does not verify semantic labels or current hardware readiness. No runtime checks,
models or service changes were performed for this review.

| Finding | Closure at discovery scope |
| --- | --- |
| F1 | CRK-O01–O12 register provenance, positive/counterexample/unknown expectations, evidence and responsibility. Later analyses are retained as owned deferrals. |
| F2 | E1–E8 distinguish source inventories from truth; D1 names a same-delivery actor/credit/bounds discriminator. D1–D9 record dependencies, owners and triggers. The holdout is explicitly unpopulated. |
| F3 | Completed preparation replay, synthetic downstream-worker compatibility and pending real-library semantic evaluation are now explicitly separate. |
| F4 | Retained frames, audio, raw responses, corrections and canonical/query projections have consumer, lifecycle and observability mappings, with unresolved ownership and implementation gates retained. |
| F5 | Dated physical inventory deduplicates hosts/guests/devices, records current reservations and stale inventory discrepancies, and assesses runtime and service/feed alternatives. H1–H6 retain unresolved readiness and approval needs. |

**Permitted next work:** draft the bounded G2 plan for D1's existing-evidence
baseline audit, fixture/evaluator protocol and smallest retained-evidence-to-consumer
path. Include outcome-linked slices, dependencies, accountable owners, source/session
separation, uncertainty and rejected-window coverage, comparison/stop rules, planned
receipts and operating assumptions. The plan must carry durable/query/correction
and actual-path tracing, bottleneck and tuning obligations into subsequent design;
the registration is not proof those facilities exist. Normal read-only investigation
inside this planning scope may continue.

This approval does not authorize executing the proposed evaluation plan, selecting
a model, completing architecture/design by declaration, changing PR #301 code,
merging, new extraction/inference/device trials, feed changes, service interruption,
deployment or altering 4 Metal / 3 RTX / CPU 0. Coral attachment is established;
active ownership and readiness remain open. Still-fawn storage health remains a
separate owner/readiness concern. G2 must be submitted at an exact revision for
review before advancement. Material outcome, authority, evidence or operating
changes reopen the affected decision.
