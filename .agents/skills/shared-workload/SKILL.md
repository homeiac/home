---
name: shared-workload
description: Implement, observe or tune workloads sharing CPU, accelerators, memory or storage, including coordinated implementation chats, mentorship and architecture feedback, using native progress and publication contracts.
---

Use the [agent journey](../../../docs/guides/shared-workload-agent.md) and
[adapter contract](../../../docs/reference/workload-adapter-contract.md). The workload
owns execution, semantic quality and canonical data; shared scripts review evidence.
Before new subsystem/custom pipeline implementation, require the
[framework evaluation gate](../../../docs/reference/framework-evaluation-gate.md).
Search beyond named vendors by capability; retain the scope-bound passing
`check-framework-evaluation` receipt and evidence review before custom implementation.
Reuse maintained framework capabilities and constrain custom code to proven gaps;
unknown fit is not permission to rebuild. Routine unchanged-design repairs may reuse
a reviewed evaluation; this gate must not interrupt healthy production.
Every effort must produce and retain
[durable outcome evidence](../../../docs/reference/workload-adapter-contract.md#durable-outcome-evidence-is-part-of-implementation)
as it runs, with per-promised-component coverage and a normal query/readback path.
Do not substitute generic completion counts or a later reconstruction/audit task.
Independent audit during implementation remains required and separate from the
owner's evidence production; neither replaces the other. Missing evidence blocks
the affected completion claim, not healthy unrelated work.
Before any substantive assignment or delegation, record each agent's
[SMART goal](../../../docs/reference/smart-agent-goals.md), including managers,
researchers, reviewers and every swarm child. Seal it with `workload.py register-goal`;
run `check-smart-goals` against the independent assignment roster before dispatch
and again with first-work evidence. Require a specific outcome, measured baseline
and target/native units, feasible evidence, user relevance, absolute evaluation
deadline, comparison plan, guardrails and executable verification. An unknown
baseline gets a discovery goal, never a fabricated zero. At closure run
`check-goal-result`: retain fresh versus recovered output, comparable before/after
windows and peer outcomes; do not claim every fix caused an overlapping gain.
Missing, late, replaced or unmeasured goals fail acceptance. Record already-started
work honestly; never backdate goals. Goal deadlines do not expire production or
require chat renewal. Use static checks before compile/type checks, then focused
counterexample tests and actual runtime evidence; CI fixtures do not prove adoption.
For execution, start `scripts/perf/workload.py` with the actual
workload/run/stage/resource IDs.

Use the [deterministic execution/layout checks](../../../docs/reference/workload-execution-checks.md):
`workload.py check-execution --contract ... --observations ... --at-ns ... --require-running`
fails on stopped/unknown/stale or missing swarm members and inconsistent operational
receipts. Feed actual adapter evidence, not agent-authored success assertions; bind
checks to the selected runner and report unimplemented adapter adoption honestly.
`workload.py check-dashboard-layout --dashboard ... --row-title ...` checks each
workload's six summary cards and two backend charts against the requested layout.
Always put ETA/time to finish first: the top-left card immediately below the
workload heading, before scope, counts, percentages or backend graphs. Keep that
card visible when the estimate is unavailable, with the actual reason; a note
elsewhere is not a substitute. State its scope, recent-rate window and assumptions.
When only part of a workload is held, retain a clearly labeled runnable-queue ETA
and show held work separately; one held item must not hide a supported estimate
for the work still progressing. Do not include unknown repair time in that ETA.
Require served JSON checks plus visual reference comparison; mini rows do not qualify.
Require the [pipeline DAG and execution waterfall](../../../docs/reference/workload-trace-view.md)
as an executive-row drill-down while preserving the six-card/two-chart overview.
Graph pipeline stages/dependencies, not service names; retain actual SDK parent/link
context across workers and publication, nested operations, parallel branches,
attempts/errors and unknown provider timing. Check exact trace-ID backend readback
and a rendered expanded waterfall separately; neither aggregate durations nor a
layout-check pass proves this. Keep partial instrumentation/visual gaps explicit,
private content out of spans, and authorized production moving.
The executive overview must include every registered workload, its actual node/backend
and service/worker, accountable owner, native-unit rate, backlog/state and freshness.
Require a deterministic inventory-to-served coverage check; missing metrics stay
visible as unknown, and completed queues remain distinguishable from stalled work.
Never combine unlike workload units into a misleading total or unlabeled shared scale.
For every workload, deliver a discoverable dashboard section alongside execution,
not only at tuning closure. Follow the playbook's
[required dashboard contract](../../../docs/methodology/distributed-ai-performance.md#required-workload-dashboard):
scope/mode/units, completed versus reused, queued/running/blocked, failed/withheld,
completion denominator/coverage, useful rate and totals by backend, drain/finish
objective, freshness and allocations. Use service SLOs instead of invented backfill
percentages/ETA; show unavailable/not-applicable reasons and owned gaps. Keep
protected configured/reserved floors and request duty separate from momentary busy
occupancy. Distinguish finite closed batches, synthetic/evaluation work and live
production. Frames, joints,
proposals and verified publications must not share a fabricated completion counter.
Reuse native state/receipt adapters and existing Grafana generators. Check accounting
and queries, publish through the authorized GitOps path, then independently verify
served revision/datasource values and the rendered section. Record timestamped
source/deployment/query/value/freshness evidence and provide the direct dashboard
link in progress updates. Local OTel or an old trial panel is not current dashboard
acceptance; keep implementation, deployment and live verification separate. Do not
claim workload/tuning completion with an undisclosed dashboard gap or start extra
work merely to make panels move. This requirement expands no execution authority.

For implementation across chats, read
[implementation coordination](references/implementation-coordination.md). Name one
manager, implementation owner, historical/domain mentors, an architecture/design owner and
a playbook/skill owner; one chat may hold explicitly combined guidance roles.
Mentors preserve context and review evidence while the implementation owner makes
the next-step decision. Keep outcome research and independent challenge ahead of
solution guidance. Respect requested non-steering observation. Feed practical
findings back to the architecture, design and reusable guidance with source/PR
evidence, and include tracing, bottleneck diagnosis and bounded live controls in
the implementation acceptance criteria from the start.

For new analyses, use the playbook's
[acceptance derivation](../../../docs/methodology/distributed-ai-performance.md#derive-acceptance-from-the-analysis-outcome)
before selecting the implementation slice. Derive questions, answer fields,
actor/event relationships, retained evidence, unknowns and counterexamples from the
outcome and domain research; do not wait for the user to supply each criterion.
Require researcher/challenger reconciliation and a traceable acceptance matrix.
Domain examples illustrate the method; they are not a mandatory model pipeline.

Pair outcome planning with
[bottom-up evidence production](../../../docs/methodology/distributed-ai-performance.md#combine-outcome-planning-with-bottom-up-evidence-production).
Quickly identify high-reuse extraction work, qualify an established route on relevant
quality/cost, and begin durable resumable production within authorized scope. Do not
extend planning after quick discriminating prototypes support a route: choose the
best-supported approach, run it, and revisit when measured results warrant a change.
Do not wait for every downstream interpretation to be solved or for the user to name obvious
prerequisites. Scale usable evidence with existing resource controls; experiment on
completed partitions while production continues. Keep producer quality and application
semantic acceptance separate, with tracing/storage/reuse built in from the start.

Apply [production continuity](../../../docs/methodology/distributed-ai-performance.md#keep-authorized-production-moving):
normal batches within ongoing scope do not require repeated user approval. Honor
requested starting concurrency and verify the actual launcher/runtime/session and
effective controls. Name renewal owners and review time before finite windows expire;
arrange continuation or handoff without waiting for another human message. Enforce
actual bounds; distinguish administrative idle from resource failure. The manager
checks live process/progress and durable output, resolves idle-work barriers and
reports verified results rather than forwarding preparation updates.
Reject [artificial production limits](../../../docs/methodology/distributed-ai-performance.md#justify-production-limits-with-current-evidence).
Pilot worker/batch/rate settings and chat-expiry windows are not standing ceilings.
Run `workload.py check-production-limits` against the selected runner's complete
effective-control inventory and current bound evidence. Retained limits require
measured contention, correctness, protected-service, hardware or explicit user
basis; a fresh wrapper cannot renew stale measurements. Fix hidden serial caps and
unnecessary ready-work barriers through the owner while preserving the baseline.
Checker failure rejects an acceptance claim, not useful production. Verify higher
unique durable throughput and peer outcomes; busy workers alone do not qualify.
Require [agent-independent production](../../../docs/methodology/distributed-ai-performance.md#run-production-without-an-active-codex-session):
native service supervision, persistent runtime/queue/checkpoints and bounded runtime
recovery must survive a closed Codex chat or spend-cap interruption. Normal approved
batches must not depend on agent heartbeats or repeated short-window renewal. Preserve
explicit resource/access limits; a continuing operating policy is not an expired-grant
override. Run `workload.py check-persistent-worker` against actual service-bound
disconnect and restart receipts, alongside the live execution check. Missing evidence
fails; `nohup`, configuration assertions and synthetic tests alone do not qualify a
deployed worker. Keep useful work independent of reporting and documentation tasks.
Also require `workload.py check-autonomous-intake`: the native dispatcher must claim
and commit eligible work beyond its preloaded assignments without agent intervention.
Refill free slots while other jobs continue. A live supervisor waiting for an agent
with eligible backlog is a failure, not idle-on-empty or autonomous production.
Require [automatic reboot recovery](../../../docs/methodology/distributed-ai-performance.md#resume-production-after-host-reboots)
and `workload.py check-reboot-recovery`: changed host boot identity, native system
startup without interactive login, restored checkpoints/budgets and new durable
output without repeating completed jobs. Login-only LaunchAgents are not proof.
Never stop a working baseline to qualify replacements or reboot shared hosts merely
to obtain evidence; use disjoint candidate work and preserve floors through handoff.
Keep actual production reboot qualification open until matching native proof exists.
When a bottleneck appears, split independent fixes into user-authorized agent work
packages with distinct ownership/tests and an integration owner; reuse existing
agents, preserve one actuator, and verify adoption rather than counting delegation
as completion. Keep useful production moving while those fixes proceed.

Before content-dependent decisions, derive the
[minimum interpretable evidence and dependency order](../../../docs/methodology/distributed-ai-performance.md#establish-interpretable-evidence-before-dependent-decisions).
Derive addressable source-bound units with extent, typed attributes, participant
references, provenance and uncertainty. Keep local clusters/tracks, cross-source
matches and confirmed person mappings distinct and correctable without repeating
compatible extraction. A whole-file transcript or description is not attribution.
Exploit native/self-describing identity evidence before requesting manual labels;
source-backed automatic attribution and later matching are separate claims, with
uncertainty and correction preserved rather than mandatory human naming.
Source alignment does not establish meaning. Test the requested category against
a near miss; separate integrity, semantics, boundary precision and output fidelity,
and invalidate rejected interpretations. Choose representations from the outcome,
not a prescribed modality pipeline.

For managed implementation, follow the
[stage checkpoints](../../../docs/methodology/implementation-stage-gates.md).
Discovery plus registered outcomes is the first approval package; plan, architecture,
design and implementation follow recorded manager decisions at exact revisions.
G1 also includes a dated physical-resource inventory and stage/runtime feasibility
map, including accelerators without endpoints. Verify ownership/passthrough and
separate hardware presence, compatibility, availability and measured suitability;
do not open a passed-through device or benchmark it merely to fill an inventory row.
Maintain a restartable audit index so a fresh agent can independently check any
stage from the playbook and artifacts. An artifact request is not approval, and
process coordination after independent discovery is not premature solution steering.

Inventory service/account concurrency limits as well as physical pools. Separate
route constraints from general scalability and quality from worker eligibility.
Use measured stage costs and transfer overhead to justify distributing work; retain
source clocks and qualify preprocessing/speed changes before promoting their output.

Apply [claim-specific readiness](../../../docs/methodology/distributed-ai-performance.md#match-readiness-gates-to-the-claim).
Name the evidence and operations each gate governs. Missing semantic observation
does not block a separately approved synthetic mechanics slice. Verify evaluator
modality access early, assess the complete helper's read/output scope, and distinguish
logical data writes from documented coordination side effects. Preserve failed
receipts; revise overly broad gates explicitly rather than repeating failed probes.

Carry required but unimplemented outcomes across narrow slices using the
[open-deliverable record](../../../docs/methodology/implementation-stage-gates.md#carry-required-deliverables-across-slices).
A reuse pilot or synthetic test closes only its named claims. Keep durable evidence
production and actual-path instrumentation separately owned and open when required;
record the next actionable step and real dependency, not just "later". Reconcile
this record at milestones without restarting approved discovery or requiring a
model winner before independent storage/telemetry mechanics can progress.
When missing evidence blocks the requested result, prioritize the smallest authorized
producer slice that closes it. Do not repeat manual-review packets that ask the user
to discover what the system was asked to find. Use targeted research/challenge to
support execution; reuse approved designs and avoid restarting broad planning.
Human review should validate useful candidates, while uncertainty remains explicit.

Before implementing or tuning a parallel pipeline, require the playbook's
[independent work contract](../../../docs/methodology/distributed-ai-performance.md#make-independent-work-independently-schedulable).
Identify retryable work units, ownership and real dependencies. Video chunks must
be independently claimable across qualified backends, persist their own results
and survive sibling failure without repeating completed work. Require explicit
timestamp/overlap/profile semantics and a per-video join. Keep video-local work
outside library-wide publication locks; shared indexing needs one incremental
owner or short transactional updates, not competing full-index replacements.
Run actual queue/runner crash and concurrency counterexamples, then prove fresh
useful throughput with protected baseline workers still running. Local parallelism,
busy processes and publication of old results do not close this gate.

Before scaling, expand stage-by-physical-pool coverage with `plan-compute-trials.py
POLICY --inventory`. Include CPUs without endpoints and deduplicate hosts/guests.
Each unmeasured candidate needs readiness/timing/quality evidence, demonstrated
incompatibility or an owned deferral/revisit. Occupied GPU slots do not exclude
independent pools. Preserve coverage gaps in the checklist.

Apply [hardware latency and data gravity](../../../docs/reference/hardware-latency-locality.md)
in architecture/design: hot working sets and CPU-cache/RAM/storage/network placement,
bytes moved, fixed access costs, bandwidth, reuse and invalidation. Compare moving
compute with staging once near compute. Run `workload.py check-locality-fitness` on
the source-bound design and add implementation regressions for repeated full scans,
fetch/decode/model reloads and unnecessary batch barriers. Enforce static checks
before compile/type checks, focused tests and live measurements; never mistake a
static pass for observed throughput or stop the working baseline to obtain proof.

Coordinate existing chats when user-authorized. Record one actuator per physical
pool, peer and scheduled reservations, expiry, rollback and acknowledged handoff.
Verify process/port/lock cleanup before another owner submits. Derive the maximum
shared allowance after measured demand/reservations; bound aggregate CPU as well as
threads/contexts, start at that ceiling and descend. Keep production workers intact.

Keep [durable queue claims separate from current process occupancy](../../../docs/methodology/distributed-ai-performance.md#keep-queue-disposition-separate-from-process-occupancy).
Stale process observations withhold active-worker claims, never SQL queue rows.
Use served dashboard/native-state comparisons to guide work and verify outcomes.

**Memory pressure and swap activity alone are warnings, not stop/step-down conditions.**
Follow the [memory-pressure rule](../../../docs/methodology/distributed-ai-performance.md#memory-pressure-is-a-warning-not-a-stop-condition):
continue useful authorized work; intervene for actual allocation/OOM failures,
repeated crashes, lost progress or breached explicit protected-workload budgets.
Keep hard bounds and incumbent floors. Separate application bugs from resource
failures, and never call a pressure-only guard stop proof of concurrency instability.

Require the actuator's executable
[pre-actuation floor checks](../../../docs/methodology/distributed-ai-performance.md#enforce-protected-floors-before-actuation)
before pause markers or service changes. Freeze deployed/reserved per-workload/backend
floors including request duty; occupancy is separate. Configured RTX=3/busy=0 must
reject baseline 0, 1 or throttled 3. Candidates, controls, rollback and intermediate
transitions cannot restart/resize/throttle protected workers for measurement. Require
an independently drainable increment; try the highest measured surplus, step down
only that surplus and reverse-repeat. Zero surplus means measure the intact baseline.
Departures are diagnostic, not qualifying capacity evidence.
Verify work bounds independently of retained-output bounds. Recheck effective
controls after initialization/calls that may reset them; compare configuration with
actual resource behavior, and retain failed qualification before a bounded retry.

Reuse production model clients, parsers, validators, queue and writer. Replay saved
responses before inference. Preserve harness failures separately from model errors.
Verify actual metadata/access/version-binding paths before timing a candidate;
measure their costs separately. Keep read-only diagnostic sampling from mutating production
queues, freeze report inputs at the cutoff, and exclude earlier/reused completions
from claimed incremental production.
Freeze source/cohort/model/prompt/extraction/rubric/environment and adapter versions.
For metadata-derived enrichment, check
[source lineage and replay meaning](../../../docs/methodology/distributed-ai-performance.md#separate-source-agreement-from-independent-support).
Copied evidence is not independent corroboration; an identical replay proves
repeatability, not source truth. Eligible native entities need not have a model job.
Verify the input to provider checksums: path/identifier hashes are reference identity,
not content versions. An exact retained-input digest does not by itself prove current
original correspondence; test same-path replacement and withhold unsupported freshness.
Count invalid/abstained quality cases in the full declared denominator; safety stops
remain partial. Review complete semantic claims, including actor/object attribution.
Revalidate claims/groups when source scope or profile changes; aggregate stability
cannot carry every pilot acceptance forward. New alternatives can reduce confidence,
and withholding a competitor does not prove the remaining candidate uniquely correct.

For a finite job, use one fixed remaining-work snapshot and combined unique useful
production across same-workload backends. Run `completion_objective.py OBJECTIVE
--at-ns CUTOFF`; `qualify-capacity` consumes that same result. Evaluation replays,
cache hits, retries and withheld outputs cannot create production gain. Passing
peer budgets alone cannot promote. Missing native readback or no projected reduction
in whole completion time holds the candidate. Keep service objectives in their own
SLO units instead of inventing durable outputs or backfill ETA.

Use declarative observer mappings and saved inputs with an explicit cutoff for
replay. Record hashed job/source/version/execution identity, immutable profile,
mode and retained-stage reuse in private attempt evidence. Sum deduplicated output
within each workload; compute combined latency from raw attempts or mergeable
histograms, never average backend p95s. Backend slowdowns are diagnostic unless a
real backend SLO exists. Protect distinct workloads separately.

Keep baseline/trial/recovery controls and reverse-repeat qualifying settings. A
slow no-increment control leaves causation unresolved; do not retry until a pass or
select a convenient baseline. Require complete sampled windows and fresh health
observations. Distinguish pending jobs blocked before inference from runnable work,
while retaining scheduled reservations. Throughput/utilization alone do not prove
a CPU, GPU or memory-bandwidth bottleneck.

Preserve data architecture: media uses the existing native-ID OpenLABEL writer,
pinned schema, revisions and independent readback. Nonmedia uses a frozen native
adapter for its existing schema/store and saved execution provenance. Do not add a
second canonical store or manufacture origin/first-commit facts. `other` is not a
verification escape hatch. Services use registered measured service contracts.

Diagnose/review closed captures with the shared CLI and use the existing supervisor
for execution. Registration, output summaries, ETA and offline qualification do not
actuate capacity. `qualify-capacity` currently returns `not_admitted`/`proceed=false`
until ordered phases, independent fresh evaluation, repeats and lease/dispatch
execution gates are implemented. Do not describe the one-increment feedback loop
as maximum-first tuning or an `eligible` sub-review as live admission.

Close the requested scope with the science journal/checklist, selected and rejected
settings, timestamps and explicit unmeasured arms. When the user requests
consolidation, report the best supported measured setup with its limits. Keep private
raw evidence under persistent storage with verified hashes/permissions; commit only
aggregate findings and references. Push changes and independently read served
Grafana values, naming GPU series as before/during the added workload so a rejected
increment is not confused with rejection of an incumbent backend.

[Playbook](../../../docs/methodology/distributed-ai-performance.md) ·
[Telemetry](../../../docs/reference/workload-telemetry.md) ·
[Media architecture](../../../docs/architecture/media-workload-contract.md)
