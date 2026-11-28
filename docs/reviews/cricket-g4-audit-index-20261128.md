# Cricket G4 fresh-review index

Issue [#250](https://github.com/homeiac/home/issues/250). Submission:
[D1 detailed design](../plans/cricket-d1-g4-design-20261128.md), same commit as this
index. Status: review requested; no execution approval inferred.

Derive criteria from these inputs before reading any review verdict:

1. [G3 audit entry point](cricket-g3-audit-index-20261128.md) links original outcome,
   published `90c59ffa` shared contracts, approved G1 registration and G2 bounded plan.
2. Exact approved [G3 architecture](../architecture/cricket-d1-g3-20261128.md) at
   `dd93685d24c175c56714e12c7246ba1174dd2740`.
3. [Manager G3 decision](https://github.com/homeiac/home/blob/1122652b746b4dee0b7a58c7213b7492813cda95/docs/reviews/cricket-g3-review-20261128.md),
   on unmerged `codex/implementation-stage-gates`. It permits G4 drafting only and
   explicitly requires Q4 to inherit Q2, coherent correction/access/publication
   watermarks, dependency invalidation and clears/concurrency/stale-receipt cases.
4. Current G4 design: candidate representations/adapters, Q0–Q4 predicates,
   invalidation matrix, L/A/N/E/P/X vector and transaction sequence, lifecycle/migration,
   F01–F14 fixtures, actual-path traces/controls and A01–A07 owner dependencies.

Read-only source investigation is against the G3 base plus retained UI compatibility
head `d5eeda7bca28d238d828d120c38339f7846a6ede` at
`/Users/kumagopa/code/home/.worktrees/cricket-highlights`. No whole-release equivalence
is claimed. Relevant seams: `scripts/knowledge-index/cricket/ledger.py`, `openlabel.py`,
`publication.py`; retained `search.py`, `api.py`; shared
`memory-acceptance/openlabel_album.py` and `schemas/media-observation-reference.schema.json`.
Preserve retained refs/readers. PR #301 remains frozen at `d4e98561`.

Source findings: generic `accept` freezes all scalar fields without individual
claim support. An early draft incorrectly said ordinary proposal writes do not
advance event revision; full inspection of `Ledger.propose` and reconciliation
shows both do. That claim was retracted to G/M/K and corrected before submission.
Independent source/rule/support/native changes remain the relevant no-event-edit
counterexamples. The design avoids treating a whole-event flag as truth, includes
full proposal/rule/support inputs in watermarks and proposes a complete local row scan
instead of an incomplete old-index overlay. No benchmark motivated that bounded
correctness choice and no local semantic accuracy is claimed.

Candidate claim-envelope/operational extension is a proposal for K/G review, not
an established shared contract or implemented schema. Exact production writer,
service/access owner and storage bindings remain unresolved A01–A03, explicitly
permitted as owned drafting dependencies by G3. B01–B03-dependent policy/mapping
choices remain provisional. The final section proposes a smallest next action for
the manager to scope; it does not execute it or infer runtime permission.

No new runtime snapshot, cohort, annotation, evaluation, model/decode/device test,
service/feed change, workload test, production write or deployment occurred.
Documentation-only checks are separate. G1 private fixtures/receipts are referenced
through their existing approved manifests; no new evaluation receipt is asserted.
Current allocation remains 4 Metal / 3 RTX / CPU 0. Unknown Coral ownership/readiness
and still-fawn storage concerns are not settled by this design.

## Review reconciliation

Read-only reviews on 2026-11-28 changed the design before submission. K and the
independent challenger identified a blocking missing native/evidence freshness
check in both query paths; the challenger also identified missing canonical scope
enumeration independent of the projection. Both were accepted and resolved with
scoped N/E acquisition/rechecks, dependent-only withholding, independent reviewed
identity preservation, complete authorized A+L set comparison and F09/F11/F14 cases.
Their re-reviews found no remaining concrete integration/design contradiction.

M's nonblocking refinements added ordinary bowled and result-versus-stumps/celebration
cases, and retained release-minus-15 approximate clip fallback when run-up is unknown.
The challenger additionally requested dismissed-participant/evidence-removal cases;
these now appear in the invalidation matrix and F06. All were accepted; none was
rejected. M's recheck found no new blocking domain finding. The proposal-revision
source correction above is retained explicitly rather than recast as a discovery.

These reviews cover proposed design only, not deployed behavior, semantic accuracy,
schema implementation or capacity. Numeric operating budgets, exact provider/owner
bindings, lifecycle concurrency tests and B01–B03-dependent support policy remain
owned A01–A07 prerequisites. Exact-head confirmations and manager advancement are
separate records; no review authorizes execution by implication.
