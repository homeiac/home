# Cricket G2 plan checkpoint review

Decision: **G2 approved for G3 architecture drafting only**.
Recorded: 2026-11-28 11:05 PST (19:05 UTC).
Manager: playbook/architecture chat `01a22334-71a9-75b1-a461-a7f40301aa39`.
Implementation owner: cricket chat `01a2234f-7b69-78a1-99cd-3e11a4b32789`.
Work item: [#250](https://github.com/homeiac/home/issues/250).

## Exact submission and approval chain

- Submitted revision: `31cf991521088c2236a647d475ce26e9d321292e`, branch `codex/cricket-g2-plan`.
- [G2 plan](https://github.com/homeiac/home/blob/31cf991521088c2236a647d475ce26e9d321292e/docs/plans/cricket-d1-baseline-g2-20261128.md), SHA-256 `36becc4dd066e386864492074c0a74b3fdaeca20619966256124a891f9ddddd4`.
- [Independent audit input index](https://github.com/homeiac/home/blob/31cf991521088c2236a647d475ce26e9d321292e/docs/reviews/cricket-g2-audit-index-20261128.md), SHA-256 `77513fb03390e997795fb46e531b9262fd7046efa80faa77b8766c0a5357fa50`.
- Approved discovery: `e946409d1896b65c59a6a55b5c150fc936fa7131`; [G1 manager decision](cricket-discovery-g1-20261128.md#resubmission-decision-g1-approved-for-g2-drafting) recorded at `9b647119ab33c6e4bbfc13e417d5f76954b83d46`.
- Operative [stage contract](../methodology/implementation-stage-gates.md) at `9b647119`; published shared architecture baseline remains `90c59ffa7bd051d3af4d24cc52fc57e725eccdcf`. Guidance-branch approval does not imply master integration or deployment.

The manager read both exact artifacts, verified their hashes, parsed their Markdown,
checked all 15 local links/anchors against the submitted revision and checked the
diff for whitespace. The diff contains only the two G2 documents; approved G1
artifacts are unchanged. No runtime, evaluation, device or service checks were run.

## Independent reviews and disposition

`cricket_discovery_gate_audit` independently reviewed the exact submission against
the original requirements, G1 approval and checkpoint contract. It found no blocking
planning gaps and recommended G3 drafting only. The manager concurs.

The cricket mentor reviewed the prospective domain/rubric design, with no blocker
to drafting. Its required bowler-credit/team-dismissal distinction was carried into
the final plan. This mentor review is not represented as an exact-head review.
Knowledge Index subsequently confirmed integration review at exact `31cf9915`,
including the final masking, denominator and credit-rubric changes, with no shared-
data blocker. Neither mentor accepted production write ownership or performed
semantic evaluation. Conditional evaluator acknowledgments are planning evidence,
not demonstrated playback access or completed annotation.

| Review area | Finding and decision basis |
| --- | --- |
| Outcome-linked sequence | B01–B05 identify lineage, reference protocol, comparison, consumer design and decision receipts. G3 may describe existing interfaces and alternatives while keeping semantic-dependent choices conditional on the unperformed audit. |
| Bounded evaluation design | Development, holdout and targeted diagnostics remain separate. Proposed caps reconcile to 20 originals, at most 16 videos/four photos, 30 unique video minutes and 90 active review minutes per semantic reviewer. Incomplete sources remain accounted for. These are proposed execution bounds, not an approved experiment. |
| Denominators and uncertainty | Delivery recall, ordinary non-wicket opportunities, no-delivery exposure, unknown facts and incomplete processing use distinct accounting. Matching cannot join deliveries through playback padding. |
| Independence and provenance | Proposal/correction payloads remain masked until first-pass labels seal. Prior exposure is declared; historical configurations cannot be pooled into a convenient baseline. Source/session crosswalk and a consistent operational snapshot remain prerequisites. |
| Durable consumer path | Exact bytes/time lineage, correction-driven filter membership, zero-analysis queries, native identities, producer conflicts, canonical readback, deletion/access and recovery remain explicit design obligations. |
| Ownership and operations | The actual production writer/service owner is unresolved and assigned to I for resolution. Actual-path traces, causal bottleneck evidence, bounded controls, pause/drain, rollback and later measured budgets carry into G3/G4. No current hardware capacity is inferred. |

## Permitted next scope and required deliverable

Proceed with **G3 architecture drafting for the bounded D1 path**: existing
services/formats to reuse, data and authority boundaries, interfaces, lifecycle and
query contracts, alternatives, tradeoffs and cross-consumer effects. Keep decisions
that depend on B01–B03 evidence explicitly conditional. Resolve the actual deployed
consumer and canonical writer/service ownership for affected architecture before
their implementation or production use; a reviewer or disposable database cannot
substitute for that owner.

Carry forward the executable source-selection and evaluator protocol, bowler-credit
versus team-dismissal evidence, matching/adjudication and timing uncertainty for
G3/G4 refinement before scoring. Specify the lifecycle, query, tracing, bottleneck
measurement and safe tuning interfaces as part of the design. Numeric operating
budgets must be grounded before authorized tests/admission. R01–R07 remain planned;
this approval does not turn proposed receipts into evidence.

Submit an exact G3 revision with an updated fresh-review entry point, alternatives
and owned unresolved dependencies for manager and architecture/integration review.
Read-only code/document investigation within architecture drafting may continue.
No bounded audit execution is granted: do not select/annotate the proposed cohort,
collect the proposed operational snapshot or execute B01–B03 under this decision.
No implementation, model selection, merge, extraction/inference/device trial,
production write, feed/service change, deployment or capacity adjustment is granted.
PR #301 remains frozen at `d4e98561`; protected 4 Metal / 3 RTX / CPU 0 is unchanged.
Coral ownership/readiness and still-fawn storage concerns remain open.

Material changes to outcomes, baseline, source scope, evaluation protocol, authority,
operating limits or service dependencies reopen affected approvals. Preserve this
decision and add a superseding record rather than rewriting its scope retrospectively.
