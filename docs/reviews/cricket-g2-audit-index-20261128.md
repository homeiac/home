# Cricket G2 audit input index

Work item: [#250](https://github.com/homeiac/home/issues/250).
Stage requested: G2 review, then G3 architecture drafting only. The submitted
revision is the commit containing this index and
[the D1 bounded plan](../plans/cricket-d1-baseline-g2-20261128.md).
No execution receipt is claimed. This is a review input index, not a verdict.

## Read independently

1. Original product: [agreed behavior](../plans/adil-cricket-highlights.md#agreed-behavior)
   at `c927165adc9705b6abc17b885ad878730bc5d6a5` and the verbatim handoff in the
   manager's [original audit inputs](https://github.com/homeiac/home/blob/9b647119ab33c6e4bbfc13e417d5f76954b83d46/docs/reviews/cricket-discovery-g1-20261128-inputs.md).
2. Published shared contracts at `90c59ffa7bd051d3af4d24cc52fc57e725eccdcf`:
   [acceptance derivation](../methodology/distributed-ai-performance.md#derive-acceptance-from-the-analysis-outcome),
   [media storage/query](../architecture/media-evidence-storage.md),
   [canonical publication](../architecture/media-workload-contract.md),
   [shared-workload skill](../../.agents/skills/shared-workload/SKILL.md).
3. Explicit manager checkpoint contract at unmerged guidance revision
   `9b647119ab33c6e4bbfc13e417d5f76954b83d46`:
   [stage gates](https://github.com/homeiac/home/blob/9b647119ab33c6e4bbfc13e417d5f76954b83d46/docs/methodology/implementation-stage-gates.md).
   This is operative task guidance, not a claim of master deployment.
4. Approved discovery at `e946409d1896b65c59a6a55b5c150fc936fa7131`:
   [outcomes/evidence/gaps](../experiments/cricket-discovery-g1-20261128.md),
   [research and challenge](../experiments/cricket-discovery-research-20261128.md),
   [hardware/ownership/integration](../experiments/cricket-discovery-hardware-20261128.md).
   These files retain their original submitted text. The later
   [G1 approval](https://github.com/homeiac/home/blob/9b647119ab33c6e4bbfc13e417d5f76954b83d46/docs/reviews/cricket-discovery-g1-20261128.md#resubmission-decision-g1-approved-for-g2-drafting)
   permits plan drafting, not the work described by the plan.
5. Current G2 plan above: derive G2 criteria from the request/contracts before
   comparing any separate review of this submission. Do not treat G1's approval
   or the plan author's conclusions as G2's expected verdict.

## Evidence access and constraints

Private existing receipts are under
`~/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-28/`:
`g1-registration`, `g1-hardware`, and `reuse-pilot`. Exact digests are in the G1
record; manager independently verified those inputs for G1. Inspect them read-only
if needed. Missing private access is a review limitation, not permission to create
replacement evidence. New audit R01–R07, holdout membership and semantic truth are
not populated; they are proposed deliverables.

Implementation PR #301 stays at `d4e98561b0c58a001a5972aa545b24d6dd04f957`.
Its sixteen-source replay is preparation reuse only; synthetic downstream-worker
and local PostgreSQL checks are separate from semantic quality and live readback.
Entire review did not run; no pass should be inferred. No code changes are part of
this G2 submission.

The plan names I as owner/first annotator, M as conditionally acknowledged independent
semantic reviewer, K as acknowledged integration reviewer, G as manager, and the
independent challenger as conditionally acknowledged scoring auditor. Exact chat IDs
and role boundaries appear in the plan. No verified
production PostgreSQL writer/service owner is known; this remains a prerequisite.

Protected allocation is 4 Metal / 3 RTX / CPU 0. Coral physical location on piglet
is user-confirmed, but active ownership/readiness remains open; never open a
passed-through device on the Proxmox host. Still-fawn storage/driver concerns are
unresolved. No model/decode/device evaluation, production write, feed/service
change, repair, merge, deployment or capacity action is authorized by this review.
Read-only review and documentation are the current scope.
