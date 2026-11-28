# Cricket G3 audit input index

Work item: [#250](https://github.com/homeiac/home/issues/250).
Submission: [D1 architecture](../architecture/cricket-d1-g3-20261128.md), at the same
commit as this index. Requested next scope: G4 detailed-design drafting only.
This index is a review entry point, not an approval or an execution receipt.

## Inputs and prior decisions

1. Original requirements and amendments: [manager's original audit input index](https://github.com/homeiac/home/blob/9b647119ab33c6e4bbfc13e417d5f76954b83d46/docs/reviews/cricket-discovery-g1-20261128-inputs.md),
   original feature behavior at `c927165`, and the later hardware/service-integration
   amendment recorded in approved G1.
2. Published contract baseline `90c59ffa7bd051d3af4d24cc52fc57e725eccdcf`:
   [shared evidence](../architecture/shared-vision-evidence.md),
   [storage/query](../architecture/media-evidence-storage.md),
   [media publication](../architecture/media-workload-contract.md),
   [acceptance playbook](../methodology/distributed-ai-performance.md),
   [shared-workload skill](../../.agents/skills/shared-workload/SKILL.md).
3. Explicit manager stage contract on unmerged guidance branch:
   [G1–G7 gates at `846a893e`](https://github.com/homeiac/home/blob/846a893e352c97c21b1fbadfbbe29c5c043e9ad2/docs/methodology/implementation-stage-gates.md).
   Its status is task guidance, not deployed master architecture.
4. Approved G1 `e946409d`: [outcomes/evidence/gaps](../experiments/cricket-discovery-g1-20261128.md),
   [research](../experiments/cricket-discovery-research-20261128.md),
   [hardware/integration](../experiments/cricket-discovery-hardware-20261128.md).
5. Approved G2 `31cf991521088c2236a647d475ce26e9d321292e`:
   [bounded plan](../plans/cricket-d1-baseline-g2-20261128.md),
   [audit index](cricket-g2-audit-index-20261128.md), and
   [manager approval](https://github.com/homeiac/home/blob/846a893e352c97c21b1fbadfbbe29c5c043e9ad2/docs/reviews/cricket-g2-review-20261128.md).
   The approval permits architecture drafting, not B01–B03 or implementation.
6. Current architecture above. Derive G3 criteria independently before consulting
   any review verdict on this submission. Prior approval is a prerequisite record,
   not an expected G3 verdict.

## Code and private evidence access

Current architecture identifies existing interfaces in the pinned G2 tree. Retained
UI/API/search/export source is at compatibility commit
`d5eeda7bca28d238d828d120c38339f7846a6ede`, worktree
`/Users/kumagopa/code/home/.worktrees/cricket-highlights`; preserve it. Current code
does not prove this entire old tree is deployed. PR #301 remains unchanged at
`d4e98561b0c58a001a5972aa545b24d6dd04f957`, in `cricket-highlight-discovery`.

Existing private deployment source receipt:
`/private/tmp/cricket-p01-deployment-20261127.json`, digest
`a57a0a0b36690f77e5f2e35a92cbb6ebd2405ca531e70f30c480e36f03de12fa`.
Its merged server source hash matches G1's existing
`/private/tmp/cricket-discovery-state-20261128.json` server hash. Architecture records
the exact hash and the limited historical correspondence. Do not inspect private
service access material or mistake this source receipt for current authority.
If that saved file is unavailable, report missing evidence rather than collecting
a new runtime snapshot under this review.

Existing G1 receipt/fixture archives are under
`~/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-28/`;
their approved manifests/digests are in G1. No new operational snapshot, cohort,
annotation or R01–R07 evaluation receipt was created for G3. Source/metadata reading
is the only new investigation. Documentation validation is separate from workload
tests; no workload tests, model/device work or production writes ran.

The implementation owner I coordinates cricket architecture and dependencies; M is conditional semantic
reviewer, K integration reviewer, G manager/architecture owner. Exact chat IDs and
conditional evaluator assignments are in G2. Actual shared GUI/export and canonical
writer operator acknowledgment remain A01/A02; manager expressly confirmed these
owned dependencies may remain open for interface drafting. No role or configured
database connection confers write authorization.

Current protected allocation is 4 Metal / 3 RTX / CPU 0. Coral ownership/readiness,
still-fawn storage health, native completion, canonical publication and actual-path
performance remain open. No review may silently merge, create scene tables, invoke
snapshot helpers that mutate, select/evaluate a cohort, change feeds/services or
claim a passed hardware/model trial. Missing evidence remains unknown.

## Review reconciliation

Read-only draft reviews on 2026-11-28 by M, K and the existing independent
challenger found no blocking architecture issue for G4 drafting. They did not
approve execution or verify current deployed equivalence. The challenger derived
criteria from G2/original requirements before inspecting the architecture.

Two challenge clarifications changed the draft: Q2 now explicitly requires
supported bowling action/role as well as supported actor, independently of Q1's
suggestion policy; actor/role/observed-anchor corrections must revalidate dependent
delivery and credit support, preserving evidence and explicit corrections. No
challenge was rejected. These are semantic invariants, not a chosen implementation.

M's credit/association rubric and timing representation obligations remain A04/A05.
K's transactional correction/access-watermark consistency, overlay completeness,
tenant/read-write boundaries, manifest/GC races and correction-lock/trace budgets
remain A02–A06. G4 must produce concrete predicates, fixtures and failure behavior;
existing adapters alone do not close them. Exact-head review confirmations and the
manager's advancement decision remain separate from this draft-review record.
