# Manager checkpoints for implementation

Use this contract when an implementation is managed across stages or chats. The
manager owns progression and evidence-backed checkpoint decisions; the implementer
owns the work within the approved scope. An implementation author's self-assessment
is not the independent review. Keep approvals durable and inspectable by a new
agent without conversation history.

[Outcome and acceptance playbook](distributed-ai-performance.md) ·
[Coordinated roles](../../.agents/skills/shared-workload/references/implementation-coordination.md)

## First deliverable: discovery and registered outcomes

Before moving to the plan stage, submit a research/discovery document and an outcome
register. Registration means persistent, addressable records linked to the work item,
not merely a paragraph in chat. Use existing repository document conventions; a
linked section or table is sufficient and no new registry service is required.

Each outcome has a stable ID, user-visible behavior, scope/non-goals, original
requirement source, priority, accountable owner, acceptance examples and verification
method. Distinguish required outcomes from proposed follow-ons and owned deferrals.
Record unknowns with an owner, required evidence and revisit trigger. Link the
research findings and alternatives to those IDs. An unmeasured metric is legitimate
at discovery; it needs a measurement/decision plan rather than an invented result.

Discovery includes current-state evidence, existing capabilities and formats,
alternative decompositions, independent research/challenge and their reconciliation.
Include a dated hardware/resource inventory and stage/runtime feasibility map using
the [discovery inventory contract](distributed-ai-performance.md#inventory-hardware-during-discovery).
Separate recorded hardware, observed attachment, current ownership/availability,
model compatibility and measured suitability. Unverified readiness stays open with
an owner; metadata inventory does not authorize a device probe or capacity trial.
Record integration/ownership effort and whether supported service/feed reuse or
temporary interruption would be needed. Any interruption/reassignment proposal
requires concrete impact, rollback and its own approval before execution.
Expose constraints, missing evidence and residual risks. It should explain the user
outcome beyond the easiest code defect to fix. A useful bounded repair may be a
legitimate slice without completing discovery for the broader product.

The manager returns a recorded decision on this package. Until approval, continue
only discovery corrections and already-authorized evidence gathering. Do not start
the next implementation stage on the assumption that silence or elapsed time means
approval. Bounded discovery experiments need an explicit scope/authorization record;
they are evidence activities, not permission for production implementation or rollout.

### Framework evaluation gate (required)

G1 includes the [framework comparison record](../reference/framework-evaluation-gate.md),
including capability searches beyond the current architecture and official sources.
Before G4 permits custom implementation, the implementation owner runs
`workload.py check-framework-evaluation` for the exact work item/scope and records the
result and evaluation SHA256 in the gate decision. The reviewer checks the cited
sources/probes and custom-gap boundary. Missing, changed, retrospective or unproven
records block custom implementation; a verbal "baseline checked" is insufficient.
An unchanged-design repair may reuse a reviewed evaluation through explicit impact
review. This gate governs new implementation, not continuation of healthy production.

### Required outcome-evidence completeness check

G1 defines what evidence will establish every promised outcome and its coverage.
G4 names the native evidence writer, persistence/recovery boundary and normal
readback query/API. G5 includes tests that missing/corrupt component evidence cannot
produce an unqualified completion claim and that retries/restarts preserve evidence.
During implementation, independent audit checks actual results and the evidence;
it does not take over generating the implementation's first coverage records.

G7 may close an outcome only when its owner supplies its durable output/evidence
links, exact scope/denominator, component states and successful normal readback,
plus the separate independent assessment. The manager must verify each required
outcome against the [evidence contract](../reference/workload-adapter-contract.md#durable-outcome-evidence-is-part-of-implementation).
A plan for another agent to reconstruct or audit coverage later does not pass this
check. Apply it to the affected promise without withholding unrelated accepted work
or changing a question about completed outputs into unfinished-work recovery.

## Stage deliverables and advancement

The default progression is discovery → plan → architecture → detailed design →
implementation/review → release admission → verification/handoff. Documents may be
sections in a small work item, but the deliverables and approval boundaries remain
explicit. A routine change may reuse approved artifacts through an impact review;
do not silently skip a gate or require new architecture prose for an unchanged design.

| Gate | Submitted deliverables | Review and approval | What approval permits |
| --- | --- | --- | --- |
| G1 discovery/outcomes | Research/discovery document, registered outcome IDs, dated hardware/resource inventory and stage compatibility map, current-state evidence, alternatives, researcher/challenger reconciliation, initial acceptance matrix and owned unknowns | Manager checks completeness against the original request and evidence, using an independent review | Author the scoped implementation plan; no production route or runtime readiness is implied |
| G2 plan | Outcome-linked slices, dependencies, owners, proposed sequence, evaluation/data needs, resource assumptions, explicit deferrals and planned gate receipts | Manager reviews scope/sequence with domain mentors; unknowns have discriminating evidence activities | Develop architecture and approved bounded investigation; no automatic model trial, implementation or deployment |
| G3 architecture | System/data boundaries, existing formats/services to reuse, authority and interfaces, lifecycle/query contracts, tradeoffs and cross-consumer effects | Architecture/design owner reviews; manager records the gate decision and affected integration reviews | Develop detailed design within those boundaries |
| G4 detailed design | Schemas/invariants, algorithms/adapters, outcome-to-test mapping, counterexamples, observability, safe controls, migration/recovery and rollout design with declared budgets | Independent technical review plus architecture owner concurrence; manager resolves findings | Implement the named slice and run its authorized local checks/experiments |
| G5 implementation/review | Exact commit/PR, tests and failed/skipped evidence, scope deviations, semantic evaluation, updated design and unresolved findings | Independent code/semantic review; manager checks outcomes and exact-head parity | Reviewed integration/merge and release preparation within user authorization; not deployment or capacity admission |
| G6 release/admission | Deployment candidate, environment/resource ownership, current prerequisites, backup/rollback, native publication and live-verification plan | Existing release/resource owners apply their real gates; manager records decision | Only the specifically authorized bounded rollout/trial; no substitution of paperwork for a missing actuator/admission capability |
| G7 verification/handoff | Independent deployed readback, quality/service/peer outcomes, recovery evidence, remaining work and reconciled docs/skills | Manager and relevant reviewers reconcile the receipts with registered outcomes | Close the verified scope and hand off; retain unverified work as open |

Read-only inspection and drafting alternatives inside an approved stage may continue.
Opening a PR does not confer gate approval. Documentation approval is not empirical
model selection; local tests are not production readback. Existing native schema,
identity, correction, resource-lease and live-admission contracts remain mandatory.
User authorization for a task does not make every proposed artifact technically
accepted, and technical approval does not grant new external-action permission.

### Parallel-work design gate

For a pipeline expected to use multiple workers or machines, G3 and G4 must apply
the [independent work contract](distributed-ai-performance.md#make-independent-work-independently-schedulable).
Submit the work-unit/dependency/ownership map, fleet dispatch and data-locality
rules, durable retry boundaries, per-result assembly and shared commit scope.
Reject unjustified whole-source executor affinity, batch barriers and global locks
around independent work before optimizing their implementation. Algorithmic
dependencies need explicit boundary/context semantics and evidence.

G5 includes actual multi-process out-of-order, stale-attempt, sibling-failure and
restart tests with the real queue/runner/writer/join. G7 additionally needs live
cross-backend completion, preserved baseline work and comparable repeated useful
throughput/peer measurements. Synthetic concurrency, deployment, cached completion
or a backlog publication burst cannot substitute for that live outcome.

## Manager record and revision handling

Maintain a linked checkpoint ledger with these fields:

| Field | Required record |
| --- | --- |
| Scope and stage | Work item, registered outcome IDs, current gate, submitted slice and next requested stage |
| Artifact identity | Paths/URLs, immutable commit or content digest, evidence environment/date and playbook revision used |
| Review | Reviewer identity, independent findings, owner responses, unresolved issues and required re-review |
| Decision | `submitted`, `changes_requested`, `approved`, or `superseded`, approver, timestamp and rationale |
| Permission boundary | Exact next work permitted; explicit exclusions, existing user authorization and resource owner where relevant |
| Traceability | Outcome → acceptance criterion → plan/design → implementation/test/readback; owned deferrals remain linked |
| Revisit | Changes that invalidate this decision and who reopens it |

The manager can make technical approvals within the user's delegated scope without
asking the user to reconfirm already-stated outcomes at each gate. Ask the user only
for a genuinely unresolved product choice or authorization reserved to them. Do not
represent the manager's approval as the user's personal sign-off.

Approval is bound to the submitted artifacts and scope. Material changes to outcomes,
data authority, algorithms, schemas or operating assumptions reopen affected gates
and dependent approvals. Review the delta; unchanged evidence can be reused with a
recorded compatibility rationale. Do not launder a failed or unperformed check into
a pass, or broaden a narrow semantic review into runtime approval. A missing required
review keeps the gate open; a justified optional-check exception is explicit.

When adopting this workflow during existing work, record the actual baseline and
available receipts. Do not fabricate historical approvals or pretend later user
requirements were in an earlier brief. Identify missing deliverables before approving
the next stage. Preserve completed work while reviewing its claims and scope.

## Carry required deliverables across slices

Use the existing outcome register/checkpoint ledger to retain required work that a
narrow slice does not implement. For each open deliverable record its requirement
source, accountable owner, current evidence/state, linked acceptance criteria,
actual blocking dependency, next executable step and revisit milestone. Distinguish
required pending work from an optional candidate and from an evidence-backed
rejection. Changing the implementation slice does not silently change the outcome.

At a pilot or PR checkpoint, reconcile what closed and what remains. A human review
packet, cache replay or synthetic query test may be useful without supplying durable
evidence production or production telemetry. Name those remaining deliverables
when required; do not close them through adjacent test coverage or indefinitely
defer them behind unrelated semantic/model selection. Work that can proceed under
existing authorization should proceed; genuinely new execution retains its own
scope. Reuse approved architecture/design and review only the affected delta.

For an extraction stage, link durable artifact/source-time/lifecycle acceptance and
actual-path tracing/controls to the same implementation slice. Storage fixtures or
trace-context markers alone do not certify a running extractor. Retained evidence
can make a review pilot inference-free without making the missing producer optional.
The manager checks this carry-forward record at the next milestone and hands it
to any successor; another general planning document is not the exit criterion.

## Fresh-agent audit at any checkpoint

This is an independent assessment of evidence the implementation already produces.
It is not the mechanism by which the effort first creates its durable outcome or
coverage records; those are required during implementation and at closure above.

Before extending a hold, apply
[claim-specific readiness](distributed-ai-performance.md#match-readiness-gates-to-the-claim).
Record which deliverable actually depends on the missing evidence. A conditional
design can remain unready for production while a named disposable synthetic slice
is admitted under its own providers, target, fixtures and limits. That slice cannot
close semantic accuracy or live-service gates. Do not make all engineering wait for
an observer capability or production authority it does not consume. Prefer one
bounded prerequisite-resolution task over another general design cycle; any new
media observation, export or implementation must still have an explicit scope.

Keep an audit index ready whenever the manager or user requests an independent check.
It contains the original request and dated amendments; exact playbook/skill revision;
registered outcomes; artifact/version inventory; current requested gate; raw evidence
locations/access instructions; role/ownership map; checkpoint ledger and prior-gate
approval history; dated hardware/resource inventory and readiness gaps; and declared
authorization/resource constraints. Keep
private source data in its existing protected store. Unavailable evidence is a stated
gap, not an invitation to reconstruct conclusions from chat summaries.

Start a fresh subagent with no inherited conversation when delegation is authorized.
Its entry point is the playbook and this audit index. Do not seed it with the expected
verdict, manager's preferred solution, suspected defect or previous review conclusions.
Provide necessary original requirements and factual constraints, not an answer key.
Ask it to derive the applicable criteria, inspect the exact artifacts and report
evidence-backed findings and the next permissible stage. Only after it records an
independent assessment should it compare prior reviews and resolve disagreements.
Prior-gate approvals remain available to verify prerequisites; separate prior
verdicts on the current submission from that factual approval chain.

The manager may request this check at any stage, and should use it for disputed
decisions, material playbook/design revisions or suspected omissions. Keep the
packet ready rather than spawning agents on every unchanged status poll. The audit
is read-only unless separately authorized; it cannot approve its own implementation,
change production or message other chats merely because their IDs are in the packet.

Reusable launch prompt (substitute only factual locations and scope):

```text
Start from PLAYBOOK_PATH at REVISION and AUDIT_INDEX_PATH. You have no prior chat
context. Independently review the submitted STAGE artifacts at their recorded
revisions against the original request and applicable playbook criteria. Derive
your assessment before reading previous verdicts. Report strengths, findings with
source locations, missing versus explicitly deferred evidence, and whether the
requested next stage is justified. Distinguish requirements known at submission
from later amendments. Read-only: no edits, external messages, inference or runtime
changes. Missing evidence stays unknown. Do not treat this review as deployment
permission or mark gates approved on the manager's behalf.
```

If the auditor cannot recover the scope/decision from the packet, fix the packet or
playbook instead of supplying private conversational hints. Record its exact input
revisions and findings so another agent can reproduce the review. A fresh opinion
does not replace the domain's tests or live evidence.

## Manager coordination without premature solution steering

Allow the researcher/challenger to frame the problem independently before offering
solution guidance. The manager may request artifacts, acknowledge ownership and
state checkpoint status without preselecting a method. Once the independent proposal
is submitted, review it substantively and return evidence-backed findings, required
deliverables and the next permitted stage. Non-steering is not a blanket ban on
manager communication unless the user explicitly asks for silence/no messages.

If the user asks for observation only until a particular decision, honor that boundary;
record the audit read-only and send findings only when that condition is met or the
user changes it. Never relay hints through a mentor to defeat the requested test.
Distinguish process coordination from solution prescriptions, and keep approvals
explicit so an artifact request cannot be mistaken for permission to proceed.
