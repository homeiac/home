---
name: shared-workload
description: Implement, observe or tune workloads sharing CPU, accelerators, memory or storage, including coordinated implementation chats, mentorship and architecture feedback, using native progress and publication contracts.
---

Use the [agent journey](../../../docs/guides/shared-workload-agent.md) and
[adapter contract](../../../docs/reference/workload-adapter-contract.md). The workload
owns execution, semantic quality and canonical data; shared scripts review evidence.
For execution, start `scripts/perf/workload.py` with the actual
workload/run/stage/resource IDs.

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

Before scaling, expand stage-by-physical-pool coverage with `plan-compute-trials.py
POLICY --inventory`. Include CPUs without endpoints and deduplicate hosts/guests.
Each unmeasured candidate needs readiness/timing/quality evidence, demonstrated
incompatibility or an owned deferral/revisit. Occupied GPU slots do not exclude
independent pools. Preserve coverage gaps in the checklist.

Coordinate existing chats when user-authorized. Record one actuator per physical
pool, peer and scheduled reservations, expiry, rollback and acknowledged handoff.
Verify process/port/lock cleanup before another owner submits. Derive the maximum
shared allowance after measured demand/reservations; bound aggregate CPU as well as
threads/contexts, start at that ceiling and descend. Keep production workers intact.

Reuse production model clients, parsers, validators, queue and writer. Replay saved
responses before inference. Preserve harness failures separately from model errors.
Freeze source/cohort/model/prompt/extraction/rubric/environment and adapter versions.
For metadata-derived enrichment, check
[source lineage and replay meaning](../../../docs/methodology/distributed-ai-performance.md#separate-source-agreement-from-independent-support).
Copied evidence is not independent corroboration; an identical replay proves
repeatability, not source truth. Eligible native entities need not have a model job.
Count invalid/abstained quality cases in the full declared denominator; safety stops
remain partial. Review complete semantic claims, including actor/object attribution.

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
