# Coordinated implementation and mentorship

Use this workflow when implementation spans authorized chats. It does not create
permission to open chats, send messages, deploy or run capacity experiments. Reuse
existing chats and authorization; create a new user-owned chat only when requested.
Routine work within an established design need not restart discovery or add roles.

## Assign ownership and hand off evidence

Record each role's chat identifier, scope and acknowledged handoff. Separate the
responsibilities even when one chat holds multiple roles.

| Role | Responsibility |
| --- | --- |
| Manager / checkpoint owner | Require stage deliverables and registered outcomes, arrange independent review, record exact-revision decisions and the next permitted scope; verify actual execution and durable progress, resolve idle-work barriers and arrange continuation before finite windows expire. Keep a fresh-agent audit index ready. May share a chat with the playbook/architecture owner but does not replace independent review. |
| Implementation owner / mentee | Own the implementation branch, next-step decisions, tests and delivery. Reconcile research and reviews; coordinate any authorized deployment through the current resource owner. |
| Previous implementation mentor | Supply prior decisions, failures, validated evidence, compatibility readers and open gates. Review proposed changes without opening a competing implementation or silently retaining runtime ownership. |
| Domain / integration mentor | Explain downstream semantics and consumer constraints; review identity, corrections, provenance, reuse and publication implications. Multiple domain mentors may participate. |
| Architecture/design owner and guide | Maintain cross-consumer contracts and design rationale. Guide tradeoffs after independent framing, review proposed shared-contract changes before adoption, and reconcile implementation findings into architecture and design documents. |
| Playbook/skill owner | Turn demonstrated process gaps into scoped, reusable guidance; maintain the playbook and skill and check that revisions preserve existing contracts. May share a chat with the architecture/design owner. |

The handoff includes user outcomes, source commit/PR, actual deployment state,
decision and experiment records, known failures, open acceptance gates, native data
ownership, active worktrees/readers, protected allocations and current leases.
Distinguish historical measured settings from current permission to use resources.
A mentor handoff does not transfer an actuator lease implicitly. Preserve the
single-owner resource coordination contract in the main skill.

For ongoing authorized production, apply the playbook's
[continuation contract](../../../../docs/methodology/distributed-ai-performance.md#keep-authorized-production-moving).
Name the producer and resource owners and the renewal-review time before dispatch.
Normal batches do not restart stage approval. Verify actual process/progress evidence
and increasing durable output; a sent message or reported plan is not execution.
Resolve an administrative handoff gap before expiry where possible, while respecting
real limits and named competing work. Record a genuine hold separately from missing
coordination. Keep improvements and guidance edits from blocking useful production.

Apply the [manager stage checkpoints](../../../../docs/methodology/implementation-stage-gates.md):
discovery/outcomes before plan, then architecture, detailed design, implementation,
release admission and verification. The implementer owns decisions within approved
scope; the manager owns advancement. A fresh agent must be able to audit the current
submission from the playbook and recorded evidence without inherited conclusions.

## Evidence ownership is not delegated to the auditor

The implementation owner produces and retains durable evidence of each promised
outcome as work is performed, with component coverage and a normal query/API that
answers completion questions without a later reconstruction project. The manager
checks this deliverable at closure. Independent audit during implementation remains
a separate obligation to challenge actual outputs and producer evidence. Preserve
both records and their authorship; an auditor does not replace the evidence writer.
Use the [native evidence contract](../../../../docs/reference/workload-adapter-contract.md#durable-outcome-evidence-is-part-of-implementation).

## Preserve independent discovery

For a new workload or material change of approach, follow the playbook's
[researcher/challenger contract](../../../../docs/methodology/distributed-ai-performance.md#research-agent-and-independent-challenger).
Give the researcher the original outcome and evidence. Give the challenger that
same request and constraints before the researcher's proposed solution. Label
inherited designs as prior decisions with assumptions, not mandatory conclusions.
Mentors provide factual constraints without preselecting the next tool or stage.

The implementation owner records the selected slice, rejected alternatives,
dependencies, acceptance evidence and owned deferrals. Research should cover the
path from source to user outcome, including evidence preparation and reuse, rather
than only model choice. Established purpose-built methods are credible baselines
when they fit; model availability is not a reason to select them.

When the user requests observation without steering, respect the specified boundary
while independent discovery proceeds. Do not send solution hints or relay them
through a mentor. An authorized manager may request the independently produced
artifacts and state checkpoint status; after submission, return substantive review
findings and required deliverables. If the user explicitly requests no messages,
keep observation read-only until that condition ends. Do not equate avoiding early
solution steering with withholding later manager coordination or approval decisions.

Distinguish a capability that was never considered from one rejected with evidence,
deferred behind an explicit dependency, already implemented, or selected but not
yet verified. If a material omission is demonstrated, trace it to the discovery,
handoff, prioritization or acceptance gap. Fix that mechanism generically in the
playbook/skill; do not turn one task's preferred technique into a universal stage.

## Record goals before delegation

The manager records a parent SMART goal before delegation. Every assigned agent,
including researchers and reviewers, has a distinct recorded goal before its work.
Use the [SMART goal contract](../../../../docs/reference/smart-agent-goals.md) and
an independently captured roster of actual assignments, not a handpicked list of
successful agents. Require `check-smart-goals` before dispatch and with native
first-work evidence; require `check-goal-result` at closure. Freeze measured
baseline, target, comparison, evaluation deadline and guardrails. Unknown baselines
get discovery goals. Preserve missed goals and actual already-started work without
backdating. A goal deadline is not a service lease or a reason to stop baseline work.

## Build diagnosis and tuning into the selected slice

Architecture/design owners must use the
[hardware latency and data-gravity model](../../../../docs/reference/hardware-latency-locality.md).
Require explicit locality/reuse and bytes-versus-round-trip costs before choosing
placement or adding workers. Put failures into the earliest useful enforcement layer:
static fitness checks, compile/type checks, focused behavioral regressions, then live
measurement. Implementation owners bind `check-locality-fitness` to their selected
source/configuration and retain actual-path tests; a declared test or passing model
does not establish deployment adoption. Keep this work parallel to useful production.

The manager and each workload owner must audit actual production limits with
`workload.py check-production-limits`. Pilot defaults, chat-expiry windows and
unmeasured worker/rate caps cannot become permanent ceilings by being copied into
a standing policy. Match runtime controls to current evidence and preserve configured
baseline duty. Assign removal of an unsupported cap or ready-work barrier to the
existing actuator; missing proof is not an instruction to stop baseline workers.
Verify end-to-end unique output and peer outcomes after adoption, not merely a
policy edit, helper deployment or higher CPU graph.

When implementation exposes a bottleneck, the manager identifies independent fixes
that can proceed concurrently instead of leaving all work behind the main owner.
Within the user's delegation authorization, assign bounded implementation packages
with distinct files/interfaces, acceptance tests and an integration owner: for
example input readiness, long-source partitioning, runtime/consumer compatibility,
receipt adapters or dashboard presentation. Reuse already assigned agents rather
than creating competing implementations. Keep one actuator per resource/workload;
support agents implement and test without launching duplicate producers.

Maintain the work-package inventory and blockers, collect tested changes, reconcile
interfaces and get the implementation owner to adopt them. Do not call spawning
agents or receiving reports a delivered fix. Recheck the actual bottleneck and
useful output after integration. Keep qualified production running while independent
fixes are developed, and propagate demonstrated lessons into shared checks.

Before implementing a new execution stage, include its observability and operating
controls in the design and acceptance record. A telemetry module elsewhere in the
repository is not evidence that this execution path is instrumented.

- Carry run/job/attempt identity and trace context through queues, subprocesses and
  remote workers. Use OTel spans for the actual stage boundaries, with correlated
  logs and metrics. Where propagation is unavailable, record an explicit causal
  link and the coverage gap. For a media extraction slice, relevant boundaries
  include queue wait, source read/transfer, decode, selection and artifact write.
- Record stage duration, errors, retries, cache/reuse mode and effective immutable
  configuration. Correlate matched resource and co-tenant observations, including
  utilization, saturation and errors, so bottleneck attribution follows evidence.
  Use targeted system profiling when spans cannot explain the cost; “DTrace-like”
  diagnosis means causal visibility, not a requirement to install DTrace everywhere.
  Name composite subprocess work honestly: one span covering decode, selection,
  transforms and encoding cannot isolate decoder cost. Resource controls cover
  inspection/helper subprocesses too when those tools perform the bounded work.
- Establish the protected baseline and highest safe shared allowance from current
  demand, reservations and measured limits. After implementation and quality are
  qualified, start capacity trials at that bounded ceiling, descend and reverse
  repeat under the existing gates. Neither “baseline high” nor spare hardware
  authorizes arbitrary saturation or changing incumbent allocations.
- Design workload-owned controls for relevant concurrency, per-worker threads,
  batching and queue/backpressure, with bounded ranges, drain/cancel and rollback.
  Apply changes at safe boundaries and record a new effective profile so live
  tuning remains attributable. Mark unavailable controls as owned delivery gaps;
  offline qualification must not masquerade as a working live actuator.
- Verify the real execution path with representative success, failure and reuse
  cases. Capture enough evidence to locate cost and distinguish useful production
  from replay, retries and cache hits. Include peer budgets and semantic quality;
  counters or a dashboard alone do not establish end-to-end readiness.
  For cache/profile migrations, exercise retained artifacts through downstream
  consumers: unchanged inputs must still reach compatible cached results. Changes
  only to application rules or context refresh dependent interpretations while
  retaining compatible observations; changes to inference inputs or profiles
  invalidate their dependent results. Zero extraction alone does not prove that
  inference was avoided. Preserve original model observations separately from
  application rules and their later reinterpretations.

Scale the instrumentation to the actual slice. Keep expensive evidence reusable
across consumers, and keep application interpretations separately versioned. This
is an implementation acceptance contract, not a claim that existing stages or
live-admission controls already satisfy it.

## Close the implementation-to-guidance feedback loop

Production execution must not depend on any participating chat remaining active.
The implementation owner installs native supervision and runtime recovery; the
resource owner supplies an authorized operating policy enforced by code. The manager
verifies digest-bound disconnect/restart evidence through `check-persistent-worker`
and independently checks native state. A swarm's management process stopping must
not stop already authorized workers, invalidate completed work or strand ready input.
Finite experiments retain their limits; no agent may silently convert them into
unbounded production authority.
Qualify candidate supervisors alongside the working baseline, with disjoint claims
and an independently drainable increment. Do not stop the baseline to produce
disconnect/restart evidence. Track reboot recovery separately: require native boot
identity and automatic startup/checkpoint/accounting proof through
`check-reboot-recovery`; no shared-host reboot is implied by the check. Login-only
services remain useful but cannot be described as unattended reboot-qualified.

Verify replenishment separately with `check-autonomous-intake`: after disconnect,
native queue evidence must show a claim and durable commit outside the initially
assigned set. Refill an available slot without waiting for every old job to finish.
Finishing a finite prepared list is useful output but is not proof of autonomous
continuation. Current eligible backlog needs actual work, bounded native polling or
retry, or an evidenced operating hold; an agent promise is not a dispatcher.

When messaging is authorized and not held for observation, send material findings
as they arise and at decision, PR-review and delivery milestones. Use a compact
record: source commit/PR and relevant artifact, observed versus inferred behavior,
reproduction or trace evidence, affected consumers/contracts, proposed change,
owner and verification still needed. Avoid repeated unchanged status messages.

The implementation owner sends shared-contract implications to the architecture/
design owner and affected domain mentors before treating a proposed change as
established guidance. The architecture/design owner reconciles design documents;
the playbook/skill owner maintains reusable process guidance. Record disagreements
and bounded follow-up evidence. Until reconciled, keep findings labeled as proposals
and retain validated contracts; mentor agreement alone is not runtime validation.

At closure, link implementation, tests/measurements, design revisions and guidance
updates or an explicit no-change rationale. Record unresolved gaps with owners and
revisit triggers, and return the result to the participating chats within the user's
communication instructions. A merged implementation must not silently leave the
architecture or skill describing behavior contradicted by its evidence.
