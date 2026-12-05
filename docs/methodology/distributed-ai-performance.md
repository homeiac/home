# Running workloads on shared compute

The workload owns execution and its data. Shared tooling owns deterministic evidence
review. Apply this procedure to new workload IDs through registered adapters; do not
copy the photo/cricket model, worker counts, schema or thresholds into another job.
Use actual service budgets when they are tighter than the trial defaults.

Use [deterministic execution and layout checks](../reference/workload-execution-checks.md)
on actual workload adapters and every declared swarm member. The CLI fails rather
than treating a plan as execution, a stale receipt as current activity or a different
dashboard arrangement as the requested layout. Keep proof of live adapter adoption
separate from passing synthetic regression tests.

## 0. Let the outcome determine the decomposition

### Produce durable outcome evidence as part of every effort

Every effort must generate and retain evidence of its promised outcomes while
doing the work, scaled to research, implementation, deployment or recovery.
Design the per-outcome evidence, component coverage
and normal readback queries with the implementation, using the
[durable outcome evidence contract](../reference/workload-adapter-contract.md#durable-outcome-evidence-is-part-of-implementation).
A generic completed count cannot establish retained keyframes, joints, semantic
actions or identified faces. Report each promised component in its actual units
and completed cohort, including verified empty results and explicit unknowns.

Before claiming an outcome complete, its owner must show that the durable records
answer both completion and coverage directly, survive normal retries/restarts, and
identify the actual result/provenance and checks performed. Missing evidence blocks
the affected completion claim, not unrelated production. Preserve valid retained
results; do not rerun models or dispatch unfinished work just to answer what already
completed work delivered. A later agent should not need to reconstruct this evidence
from chat or scattered logs as a normal completion step.

Independent audit during implementation remains required and separate. The owner
produces the evidence; the independent reviewer checks actual outcomes and challenges
its completeness/correctness. Neither obligation replaces the other. Keep both
records and distinguish producer verification from the independent assessment.

### Required framework evaluation before custom implementation

Before designing or implementing a new pipeline, scheduler, dispatcher, retry system,
transport, storage/index layer or other material subsystem, complete the
[framework evaluation gate](../reference/framework-evaluation-gate.md). Search by
user outcome and required capabilities, including frameworks the user did not name;
checking only vendors in the existing design does not satisfy this gate.

Compare the current system, maintained purpose-built frameworks and a thin adapter
before proposing replacement custom machinery. Require official documentation,
maintenance/adoption evidence and a requirement-by-requirement fit assessment.
Demonstrate a claimed blocker with a bounded probe or authoritative documentation;
"not installed", "unfamiliar" and an unchecked assumption are not rejection evidence.
Unknown fit means more discriminating discovery, not permission to build custom code.

The implementation owner must run `workload.py check-framework-evaluation` against
that work item's exact scope and retain the pinned receipt before custom work starts.
The manager/reviewer rejects advancement without it and checks the evidence itself.
A checker pass establishes record consistency, not that the research conclusion is true.
Limit custom code to demonstrated gaps and explicitly reuse supported capabilities.
An unchanged-design repair may reuse an approved evaluation with an impact review;
a new layer hidden inside a "fix" may not. Keep production running during evaluation.
Do not backdate records or restart running services to satisfy this documentation gate.

### Record every agent's SMART goal before work

Measured **before-and-after useful outcomes** are a required acceptance metric.
Activity, worker counts, higher utilization, a deployed fix or a passing dashboard
check do not establish improvement. Every manager, researcher, implementer,
reviewer and delegated swarm member records a SMART goal before substantive work
on its assignment. The manager records the parent goal before delegation and
captures a complete assignment roster; each child gets its own bounded goal.
Do not omit a reviewer or short-lived helper because it does not run production.

Record these fields in the [SMART goal contract](../reference/smart-agent-goals.md):

| Requirement | Record before starting |
|---|---|
| Specific | Named owner, assignment, parent assignment, exact outcome and source/configuration scope. |
| Measurable | Native metric, unit, statistic, sampling/denominator, measured baseline, target and direction, before/after comparison plan and evidence references. |
| Achievable | Evidence supporting the approach and feasible scope; identify uncertainty instead of inventing confidence. |
| Relevant | How the assignment advances the user's outcome and its parent's goal. |
| Time-bound | Absolute evaluation deadline and verification plan. This is a review checkpoint, never an expiry of useful production. |
| Protected outcomes | Measured guardrails, including preserved baseline duty and peer outcomes where applicable. |

An unknown baseline requires a **baseline-discovery goal**, with an explicit
unknown reason and a target to establish the measurement. It is not zero and cannot
support a speedup claim. Code, research and review work can use binary acceptance
or a finite deliverable metric; do not invent throughput for documentation. A
goal must be useful and testable, not an arbitrary ambitious number.

Use `workload.py register-goal` to seal the assignment exclusively with the actual
clock. Before dispatch, run `check-smart-goals` against an independently captured
assignment inventory. After work starts, bind its first native work event and
recheck chronology; after completion run `check-goal-result` against the frozen
target, executed verification and guardrail measurements. Missing child goals,
retrospective registration, changed targets/baselines, mismatched scope/units,
replay counted as fresh output, missing verification and failed guardrails fail
acceptance. A result check also requires the bound prework check; numerical target
attainment alone is insufficient. Retain missed, late and incomparable outcomes.

Preserve original records. A scope change creates a linked new assignment before
the new work, not an overwritten target. Work already underway without a goal is
recorded as such; never backdate it or stop healthy workers to manufacture a clean
history. Inspect the required context under an explicit discovery goal when the
implementation goal cannot yet be specified. These checks enforce evidence
consistency, not authenticity of an agent-authored roster: native assignment,
first-work and measurement adapters remain required for an operational claim.

Put each invariant in the earliest reliable layer: static contract/source checks,
compile/type checks, focused fail-before/fix-after tests, then actual runtime
readback. CI runs the deterministic checker regressions. Each owner must additionally
run them on its selected artifacts and retain actual checker receipts; passing
fixture tests is not proof that a live swarm adopted the contract. Keep production
independent of this reporting and acceptance work.

For performance claims, compare fresh useful outputs over comparable closed
windows and retain source mix, bytes/duration, recovery/reuse, warmup, downtime
and peer outcomes. Label overlapping changes or different cohorts explicitly;
do not attribute a combined gain to every individual fix. Functional continuity,
stage-cost reductions and end-to-end throughput gains are separate claims. Report
unmeasured improvements as unmeasured rather than running needless work after a
queue is exhausted.

For managed implementation, use the
[stage deliverables and approval contract](implementation-stage-gates.md).
Research/discovery plus registered outcomes is the first submission; approval
permits the plan stage, followed by architecture, design and implementation
checkpoints. Keep exact artifact versions and a fresh-agent audit index. The
manager's technical approval and any required user/resource authorization are
distinct. Existing work is mapped honestly into these gates, not retrospectively
given approvals it never received.

Do not default to CPU, GPU, LLM, VLM, computer vision, vectors or any other tool
family. Establish what the user must be able to do, then research how to divide
that problem. Select methods for those subproblems; choose hardware and tune
each producer once its evidence quality is adequate for the intended uses. Do not
wait for every downstream correlation or interpretation to be solved. Existing deployments
are candidates and constraints, not the problem definition.

Outcome-led does not mean treating every approach as equally plausible. Research
established, purpose-built methods for each subproblem first and use them as the
baseline when they fit. Object detection, pose and tracking are direct baselines
for locating subjects and measuring posture/movement; a general language model is
not an interchangeable default. Model-zoo maturity supports the choice of baseline,
while task-specific evidence establishes whether it solves this library's problem.

### Combine outcome planning with bottom-up evidence production

Discovery must identify both the useful answers and the reusable groundwork that
makes many answers possible. Quickly inventory available sources and existing
artifacts, then identify the high-reuse producers: transcription, detection,
motion/face tracking, keyframe extraction, OCR, metadata or embeddings as applicable.
The researcher proposes this bottom-up work alongside the outcome decomposition;
the challenger checks omissions and whether proposed extraction supports several
likely analyses. Do not wait for the user to enumerate obvious producers or for a
downstream interpretation failure to expose every missing prerequisite.

Use a small representative quality/cost check to choose an adequate established
route, then start durable, resumable production across the authorized source scope.
Time-box quick prototypes of the few plausible approaches around the uncertainty
that changes the decision. Compare useful evidence quality, coverage and full-stage
cost on the same representative inputs, then select the best-supported route and
run it. Do not turn discovery into an exhaustive model tournament or keep planning
after enough evidence supports a choice. Record the decision and material revisit
triggers; monitor production and change course when observed failures warrant it.
Scale the useful producer with measured resource allowance and existing controls
while applications explore correlations and interpretations on completed evidence.
Producer acceptance covers source/time/geometry fidelity, relevant subject/language
coverage, uncertainty and useful retained output; it need not prove every future
semantic query. Interpretation experiments have their own acceptance criteria.
Conversely, producing more inadequate observations is not useful scaling.

For each selected producer, name its reusable units, consumer uses, quality gate,
full-scope workload and remaining-work estimate, storage/query contract, compute or
service route, owner and earliest authorized start. Measure progress in unique usable
evidence with explicit gaps, not merely attempted files. Keep per-stage tracing,
checkpoints, current reservations and bounded controls in the first implementation.
When the user authorizes a library-wide evidence producer, a motivating application
or album must not silently narrow eligibility. Register the full authorized scope
and separate consumer subsets, sampled development cohorts and long/large-source
backlogs. Library frame/pose/tracking production remains reusable across applications;
application-specific interpretations do not define its extraction queue.
Independent stages can run concurrently when budgets permit. Start downstream
experiments as usable partitions arrive; neither wait for the entire library nor
turn production into repeated one-off manual-review exercises.

For the audio task, timestamped transcription and attributed sections were reusable
groundwork for later content decisions. Route selection must test multilingual and
complex speech quality; local availability or CPU cost alone cannot pick the winner.
For cricket, CPU-oriented motion/person/face tracking, durable frames and audio
transcription are obvious candidates to assess early, with expensive identity or
semantic interpretation kept separate where possible. These illustrate discovering
shared evidence needs, not a mandatory pipeline for every workload. Reuse established
route evidence while its language, source and runtime assumptions hold; broaden
validation as production encounters new strata without restarting every decision.

### Keep authorized production moving

Once a producer is qualified for its stated evidence scope, run resumable production
within the current resource agreement. A completed batch is a checkpoint, not a new
discovery or user-approval gate. Honor an explicitly requested starting concurrency;
record actual ready, input-waiting, CPU-active and completed workers separately.
Do not silently replace the requested count with a serial ramp. Adjust the added
work from observed useful output, actual failures and protected workload outcomes.

Before dispatch, the implementation owner verifies the exact runtime/model paths,
required session registration, source/profile binding, disjoint claims, output
adoption and owned-process cleanup using the launcher that will actually run. Check
its effective controls against the current policy; prose changes do not update an
old executable. Fence or clearly deprecate obsolete launchers so a fresh agent
cannot accidentally restore superseded stop rules. Preserve historical receipts.

Production must satisfy [agent-independent supervision](#run-production-without-an-active-codex-session).
Finite trial windows are not a substitute for an approved continuing production
policy. For genuinely finite resource windows, record the resource owner, producer owner, cumulative
byte/work limits, latest dispatch, cleanup deadline and a renewal-review time early
enough to decide continuation before expiry. The two owners review fresh source and
peer evidence and arrange continuation or a named competing-work handoff while
production is still running. Ordinary coordination within ongoing user scope must
not wait for another human message. Never silently extend an expired limit: if
renewal is unresolved, drain the affected increment and record administrative idle
time, the missing decision and responsible owner. Resume through that owner as soon
as the constraint is resolved; do not call a missing handoff a capacity failure.

The manager verifies actual process/progress evidence and increasing durable output,
rather than treating a plan, sent message or configured worker count as execution.
When ready authorized work is idle, resolve the concrete barrier with its owner.
Keep unrelated qualified producers and downstream consumers moving. Do not add a
new checkpoint for each normal batch or delay useful work while documenting a lesson.

Require launcher-level regression cases for missing session/runtime prerequisites,
pressure/swap warnings with continuing useful output, expired bounds without an
extension, restart with unreaped children, and idempotent adoption after interruption.
The continuation record must also demonstrate a renewal decision before expiry or
an explicit bounded drain/idle/handoff outcome. Record these as implemented evidence,
not as proof supplied by this playbook. Report verified changes, material output or
an actionable blocker; repeated status relays do not fulfill management ownership.

### Justify production limits with current evidence

**Do not impose artificial limits on authorized production.** Pilot worker counts,
batch sizes, source-rate caps and chat-expiry windows are not permanent production
ceilings. Retain a limit only when current evidence ties its effective value to
measured contention, a correctness invariant, a protected service requirement, an
actual hardware constraint or an explicit current user limit. A former experiment's
configuration, an idle graph, a warning signal or an agent's preferred round number
does not establish that justification.

Inventory every control in the selected execution path, including nested launchers,
service configuration and provider limits. Record the control's unit, actual value,
scope, owner, binding evidence and conditions that invalidate its justification.
Freshness follows the evidence: contention and peer measurements need current native
clocks; unchanged correctness proofs and standing user instructions remain governed
by their selected policy/artifact bindings and actual revocation conditions. Do not
invent a periodic user-renewal or retest deadline for an otherwise valid static bound.
Check the deployed value, not only the proposed policy. A declared ten-worker pool
with a hidden serial launcher or a lower effective request rate has not passed.
Do not require an all-inputs-ready batch when verified ready work can safely proceed;
do not idle compute behind finalization when disjoint extraction can overlap a fenced
writer within supported queue/storage bounds. Preserve backpressure that has a real
correctness or measured resource basis.

Use `workload.py check-production-limits` and the
[production-limit evidence contract](../reference/production-limits-contract.md).
The check must reject missing/extra controls, config/effective-value disagreement,
stale or wrong-runtime evidence, pilot-only justifications and chat-dependent expiry.
Run it for each workload and independently launched swarm member. Receipt consistency
does not prove that an adapter has discovered every hardcoded limit: inspect the
actual selected code path and keep adapter coverage gaps explicit. Test that path
with counterexamples, rather than supplying an agent-authored pass assertion.

Remove or revise unjustified limits through the owning actuator while useful work
continues. Missing evidence fails the acceptance claim; it is not an instruction to
kill a working baseline, discard current limits blindly or wait for another user
message. Genuine finite experiments and explicit user budgets retain their bounds.
Neither a checker nor a warning authorizes bypassing access controls or an approval
rejection. Do not import fixed experiment durations/freshness constants as production
limits merely because the shared trial checker uses them.

Select the highest supportable useful concurrency and input rate from current work,
reservations and measured outcomes. Keep configured baseline workers and request duty
intact; independently drain only added work when actual outcomes require it. Compare
unique new durable completions, end-to-end elapsed time and protected-service outcomes
before and after the change. CPU busy time, configured slots, replayed results and
historical imports are not throughput gains. If another stage limits useful output,
fix that stage in parallel instead of repeatedly increasing workers or preserving an
obsolete cap. Revisit constraints when input locality, runtime, peers or workload mix
changes; standing workers must apply the current policy without agent heartbeats.

### Run production without an active Codex session

**An approved production worker must keep operating when Codex closes, its chat
ends, or its workspace spend cap is reached.** Codex changes and observes the
system; it is not a required parent process, renewal heartbeat or per-batch scheduler.
Use the workload's existing native service manager (for example launchd, systemd
or Kubernetes) with durable queue claims, checkpoints, runtime/model artifacts,
service configuration and telemetry. A detached shell or `nohup` alone does not
establish restart supervision. A login-scoped service must explicitly disclose
that scope; do not claim logout or machine-reboot recovery without testing it.

Native supervision is necessary but does not prove autonomous intake. A service
that finishes preloaded assignments and then waits for an agent is not continuing
production. Require `workload.py check-autonomous-intake` alongside the persistence
check: demonstrate a native queue claim and durable result outside the original
assignment set after the agent disconnects. Refill a free slot while other jobs
continue; never require a whole cohort to drain just to prove replenishment.
With eligible backlog, current evidence must show actual work, bounded native
poll/retry, or an evidenced input/authority/budget hold. A living supervisor or an
agent's next-assignment promise is insufficient. Tests use disposable fixtures;
native acceptance observes normal work without stopping the protected baseline.

Agree the continuing operating policy once within the user's authorized scope:
concurrency, input rate, cumulative or rolling work budgets, protected floors,
current-access checks, pause/resume conditions and stop authority. The runtime
enforces those limits and records decisions without asking a chat to renew every
ordinary batch. This is not permission to silently extend an explicitly finite
grant, remove source checks or work around an approval rejection. Budget exhaustion
or a real external constraint pauses affected work with a durable reason; it must
not discard progress or mislabel administrative idle as hardware failure.

Put bounded retries, backoff and error classification in the worker. A transient
transport/access-check timeout may retry within the policy; an explicit access
denial, deletion or source-version mismatch must withhold affected work. An input
failure must not strand already authorized ready jobs or kill unrelated workloads.
Restart reconciles outstanding claims and owned children before dispatch, resumes
checkpoints and adopts durable outputs idempotently. Observe service identity,
current process state, useful output, queue dispositions and retry/pause reasons
from native state; dashboards cannot depend on a chat refreshing assertions.

Acceptance requires actual controlled evidence, using disposable work where possible:

**Preserve the working baseline throughout replacement and qualification.** Do not
stop, restart, resize or throttle it to test a candidate supervisor. Qualify the
candidate alongside it using disjoint claims and an independently drainable
increment. A handoff must preserve the configured floor and request duty at every
transition, prove useful replacement output and reconcile claim ownership before
retiring the old process. A loaded but idle replacement is not baseline continuity.
If the baseline has already failed, restore the smallest qualified working path;
do not make optional redesign or reporting a prerequisite for useful production.

- Disconnect the management session while the native supervisor remains active;
  verify additional durable work completes without another agent turn.
- Restart the supervisor through its native manager; verify a new process instance
  resumes the same queue/checkpoint and produces new output without rerunning work
  already committed before the restart.
- Exercise transient timeouts, permanent access denial, budget exhaustion and
  duplicate/replayed completion; retain failed and successful receipts separately.

Run `workload.py check-persistent-worker` with digest-bound deployment and lifecycle
receipts as well as the existing live execution check. Missing evidence fails;
configuration booleans, a synthetic test or an agent saying "still running" do not
qualify a deployed service. The offline check verifies supplied evidence consistency,
not remote process truth or authorization. Keep deployment adoption open until the
native observations and disconnect/restart tests exist. Finite experiments may keep
explicit deadlines, but cannot claim this production acceptance by relabeling them.

### Resume production after host reboots

**Production workers must resume automatically after a host reboot without Codex
or an interactive login.** Native startup must be enabled in a system/cluster boot
domain, with runtime, model files, credentials/access mechanism, queues, checkpoints
and resource accounting available in that domain. A GUI LaunchAgent, user shell,
surviving process ID or `RunAtLoad` alone does not demonstrate unattended boot
recovery. Preserve useful login-scoped workers while qualifying a boot-capable
replacement; disclose their limited scope until the stronger evidence exists.

On boot, wait with bounded readiness checks for storage, network and access services;
do not confuse a temporary unavailable dependency with authorization. Denied access,
deleted sources and changed versions remain withheld. Reconcile abandoned claims and
checkpoints before new dispatch. Preserve lifetime charges and finite remaining
budgets across reboot; only an explicit rolling-window policy may expire rolling
usage. A reboot must not reset allowances or cause completed work to be re-extracted.

Run `workload.py check-reboot-recovery` against native, digest-bound receipts. The
check requires a changed **host boot identity**, automatic native startup after that
boot, restored queue/checkpoint and accounting, and newly committed output without
re-executing completed jobs. Current observations must match the tested host, new
boot, service instance and deployment. Restarting a process within the same boot,
using another host's proof, logging in manually or reporting only configuration
flags fails this acceptance claim.

Do not reboot shared hosts or drop a working baseline just to manufacture proof.
Use an authorized isolated qualification environment or evidence from a separately
authorized maintenance/unplanned reboot. Isolated-test evidence does not certify a
different production host/service. Keep production reboot acceptance explicitly open
until matching native evidence exists; the offline checker validates consistency,
not the truth of arbitrary receipts or permission to reboot.

### Establish interpretable evidence before dependent decisions

Work backward from the requested answer or transformation to the minimum
interpretable evidence it needs. Name the representation, its required coverage,
how it will be qualified, and the dependency order **before selecting compute or
making a content-dependent edit**. Recover suitable existing evidence first;
produce missing evidence instead of inferring meaning from workflow conventions.
When a concrete evidence gap blocks the requested result, make the next bounded
slice produce that evidence under the available authorization. A gap register is
not progress by itself. Do not keep handing empty or inadequate candidates to the
user to discover the moments, entities or answers the system was asked to locate.
Reuse approved design and storage/telemetry mechanisms, and use targeted research
and challenge to resolve execution choices without restarting broad discovery.
Human review can qualify candidates; it should not silently replace the missing
discovery capability. Measure useful evidence produced, coverage and resource cost
before calling the route fast or scalable.
The researcher must discover these prerequisites without waiting for the user to
name transcription, OCR, tracks, keyframes or structured observations. Choose only
representations that can support the particular claim; none is a universal first step.

The reusable output is **addressable evidence units with attributed properties**,
not merely a whole-file description. Give each unit a stable reference, source/version
binding, temporal or spatial extent where applicable, typed content attributes,
participant/entity references, provenance and uncertainty. Bind each attribute to
the unit or participant it describes; co-occurrence does not establish attribution.
Keep raw observations, derived interpretations and human corrections independently
versioned so applications can revise attributes or identity mappings without repeating
compatible expensive extraction. Missing attributes remain explicit gaps.

Derive the units and order from the outcome: audio may need sections, utterances,
sound events and speaker references; images may need regions and depicted entities;
video may need frame observations, tracks and events. Plain transcript text alone
does not establish speaker attribution or reusable segment semantics; reuse qualified
attributed or structured transcripts when available. Distinguish a local
speaker/track label, a proposed cross-source match and a confirmed person mapping.
Unresolved identities stay usable as anonymous scoped references and can be mapped
later without relabeling the original observations. Do not prescribe an extractor
or require every modality for every analysis.

Use native or self-describing identity evidence before asking the user to label
every entity. Content can support automatic attribution under the task's authorized
policy: for example, a source-linked self-introduction may name a speaker cluster.
Retain the exact claim/span, attributed speaker, method and uncertainty; distinguish
self-identification from someone else's introduction, a mention, quotation or an
uncertain recognized name. Later cross-source matching is a separate claim. Human
correction remains available; human naming is not mandatory for every supported
attribution, and an automatic attribution does not create a native identity record.

Names and aliases are attributes, not entity keys. Include a namesake fixture:
two distinct entities share a name, receive different user-supplied aliases and
remain separate under later matching or label changes. Retain explicit user
separation as a versioned correction constraint; a matching name must not override
it. Correct labels and mappings without repeating compatible extraction or upgrading
the confidence of the underlying observations.

Transcription was a missing prerequisite in the recording-edit incident linked
below, not the generic pipeline. Whatever representation is selected, qualify its
content, attribution and boundary precision before relying on it for a dependent
transformation. Filenames, alignment, project metadata and repeated structure can
establish placement without establishing meaning or edit intent.

Before applying a category-dependent transformation, test a positive example and a
near miss that must be preserved. For example, general feedback after an interview
is not necessarily personal feedback about the interviewer. Include ambiguous
targets, negation and code switching when relevant. Retain the user's rejection as
invalidating evidence for dependent interpretations and edit candidates; preserve
the raw evidence and do not reuse the rejected candidate as an accepted example.
Follow verified source lineage into copies/exports so a changed file identifier
cannot silently revive a rejected interpretation. Bind transfer to verified source
versions and measured interval/region correspondence, retaining drift and mapping
uncertainty. Carry the original rejection and provenance to the supported overlap;
apply its decision only where its task, claim and context still hold. An export
that removes surrounding context needs reassessment, not automatic semantic transfer.
Adjacent material remains independent. Unverified correspondence is unresolved, not permission to
reuse the rejected interpretation or extend its correction to the whole derivative.
Integrate this dependency record into the existing acceptance matrix and checkpoints,
without adding a separate approval ceremony.

Keep transport integrity, input-interval coverage, recognition accuracy, semantic
category, timestamp precision, edit-boundary confidence and output fidelity as
distinct claims. Hash equality, matching emitted text and a completed job do not
prove that the source meaning survived. Qualify speed changes, resampling, compression
or other preprocessing on representative content before promotion, including
multilingual/code-switching material, consequential details and first/last content
where applicable. Preserve original source clocks separately from transformed
playback and server-session clocks; an uncalibrated clock is not a source-word
boundary. A useful draft may still carry unresolved intervals and require review.

Persist reusable evidence with source hashes, available model/runtime identity,
prompt and preprocessing versions (including speed), interval coverage, uncertainty
and resumable per-interval receipts. Record unavailable identity fields as unknown.
Correction and interpretation revisions must not overwrite original responses.
Use the existing [storage contract](../architecture/media-evidence-storage.md) for
retention, invalidation and consumer reuse. The
[recordings retrospective](../reviews/recordings-evidence-dependency-20261129.md)
records the failure that exposed this missing dependency check.

### Make independent work independently schedulable

Before accepting a parallel pipeline design, identify its smallest useful,
retryable work unit and the actual dependencies between those units. Require a
work/dependency and ownership map, not just a list of machines or thread counts.
For video extraction, the normal unit is a source-version-bound time chunk;
different chunks of the same video must be eligible for different qualified
workers and physical backends. A video-level claim may coordinate the plan and
join, but must not implicitly reserve all its computation to one machine.

For each stage, record the unit identity, inputs, durable output, claim authority,
eligible executors, retry/invalidation rules, data location and join dependency.
Explain any serial stage with a real data or semantic dependency. Treat a global
lock, whole-video remote assignment or fixed worker cap as a design decision that
needs evidence, not an inherited constraint to optimize around. Challenge the
decomposition before tuning the same serialized implementation.

The design and implementation review must establish these properties:

1. **Independent execution and retry.** A chunk identity binds source and version,
   interval and original timestamp basis, extraction/model profile and boundary
   policy. Attempts have separate ownership and fencing. A stopped, slow or failed
   chunk cannot drain healthy siblings or unrelated videos. A late or duplicate
   result cannot replace a newer accepted attempt. Completed compatible chunks
   survive process, coordinator and host recovery without another model run.
2. **Fleet scheduling.** Use the existing canonical queue and resource owners.
   Admit ready chunks dynamically on currently available, compatible workers,
   including independent CPU pools; do not wait for the rest of a batch or pin a
   whole video's chunks to its first executor. Refill a freed worker as soon as
   eligible work and its resource/source checks permit. Use measured resource,
   storage and transfer backpressure, not arbitrary per-video count ceilings or
   elapsed evaluation windows as production limits. Retain explicit reasons for
   idle, held, incompatible or unobserved backends.
3. **Portable data and correct boundaries.** Reuse verified node-local caches or
   transfer only the inputs needed by the selected chunk. Account for decode,
   seek, transfer and startup costs. Preserve original PTS, frame ownership,
   transforms and source version. Stateful methods must declare required overlap,
   context or state transfer, and the deterministic trimming/merge rule; never
   assume arbitrary cuts preserve tracking, audio or temporal-model semantics.
   Different backend profiles retain their actual provenance and must satisfy
   the declared compatibility/quality contract before their outputs are joined.
4. **Local completion, local join.** Persist and validate each chunk's immutable
   result independently. Only that video's assembly waits for its complete
   required interval coverage. Deduplicate overlap and prove no missing or repeated
   frames/events; finalization failure retries the join, not completed extraction.
   Another video's failure or incomplete coverage cannot block this result.
5. **Short shared commits.** Per-chunk computation, transfer, verification and
   result storage must not hold a library-wide publication lock. Separate durable
   accepted evidence from derived search projection using the existing native
   authority and a recoverable handoff. Give shared projection one explicit owner
   or a transactional/version-checked update path; apply independent results
   incrementally without rebuilding all prior evidence for each one. Preserve
   coherent reader revisions, current access enforcement and crash replay. Do not
   simply build concurrent full snapshots and rename them: that loses another
   publisher's update. A short atomic shared transaction is legitimate; long
   video-local work inside it is not justified by avoiding duplicate video jobs.

These requirements are an architecture acceptance gate. A locally parallel runner,
more busy processes, faster hashing or a fairer global lock does not establish
independent fleet execution. Do not require artificial partitioning where the
algorithm has a demonstrated indivisible dependency; state that exception and
keep other independent work runnable.

#### Separate execution retries from durable ownership

Use the executor's native retry policy for repeatable computation. For example,
configure Daft's function retries and pass a stable claim ID into every
re-execution. Use the canonical durable queue for cross-host ownership,
source-version checks and final publication. [Daft function retries](https://docs.daft.ai/en/stable/custom-code/func/)

- A claim transaction selects and records one eligible unit. With PostgreSQL, a
  queue can use `FOR UPDATE SKIP LOCKED` and commit the attempt and lease before
  model calls, file transfers or other expensive work. A replay of the same
  claim ID returns that attempt and indicates if a newer attempt superseded it.
  [PostgreSQL locking clauses](https://www.postgresql.org/docs/15/sql-select.html#SQL-FOR-UPDATE-SHARE)
- Record the provider request identity before dispatch. Reuse a compatible saved
  reply and use provider idempotency or status lookup where available. Hold an
  unknown outcome for reconciliation. Lease expiry alone cannot establish what
  the provider executed.
- Publish the result and mark the unit complete in one short transaction.
  Enforce source, version and scope ownership with database keys and a current
  attempt check. For a lost commit reply, replay the same operation ID. An exact
  replay returns the committed receipt and changed content conflicts.
- Trace claim, input preparation, provider call and commit separately. Count
  distinct committed results at the requested scope. An active worker,
  attempted inference, replay or saved clip does not add another finished video.

The [video queue example](../blog/2026-12-04-daft-postgres-video-queue-locking.md)
shows a concrete claim, the lost-reply cases and how a claim failure appeared in
the trace.

#### Execute the independence counterexamples

Exercise the actual queue, runner, result writer and join through separate worker
processes before rollout. Keep synthetic mechanics proof separate from live
backend/quality qualification. The acceptance record must include:

- One source with chunks completing out of order on at least two distinct backend
  adapters; another source completes while one chunk of the first is stalled.
- Lost claim and commit replies replay their identities. Duplicate delivery leaves
  one durable result. A repeatable failure can retry safely, and a killed worker
  with an unknown provider outcome holds for reconciliation before another call.
  Completed siblings keep their digests and model-call counts, and an older
  attempt cannot publish over the current one.
- Coordinator restart, duplicate delivery, access/version change and a crash
  between result persistence and acceptance recover without lost or double credit.
- Boundary overlap and short/last-chunk fixtures match the declared serial
  reference's PTS/coverage and semantic tolerances; incompatible profiles fail.
- A deliberately stalled shared index does not stop independent chunk computation
  or durable result acceptance; recovery exposes every accepted result exactly
  once and preserves a coherent reader revision.

#### Prove useful gain while preserving the baseline

Keep incumbent production claims and workers running. Qualify and add the chunk
path on available workers, allowing existing whole-video jobs to finish. Never
claim capacity merely from a PID, queue depth or an empty endpoint. Freeze before
and after windows, input/profile/mix definitions, source availability, peer budgets
and the gain target before the changed path is activated. Include copy, decode,
assembly and indexing in end-to-end measurements; preserve handoff and outage time.

Report unique newly processed source seconds and verified whole-video outputs per
wall minute, plus unique chunk progress, boundary overhead, queue age and per-backend
contribution. Deduplicate overlapping intervals and retries. Separate fresh model
work, carried-in partial work, cached reuse and delayed publication of old results.
Do not relabel a backlog flush as new compute throughput. Use complete repeated
windows with comparable input mix and protected-peer outcomes; an improvement
claim requires independently verified useful gain, not only a passing safety test.
If supply, peer conditions or source mix prevent a comparison, retain the measured
result and continue resolving the owned gap without declaring success or stopping
the baseline. The existing completion objective remains the whole-job criterion.

### Research agent and independent challenger

For a new workload or a material change of approach, use two distinct agents:

1. **Outcome researcher:** derive user-visible outcomes, failure costs, constraints
   and acceptance examples from the request and existing evidence. Inventory prior
   results and upstream solutions. Propose alternative decompositions, including
   reuse, deterministic methods and human correction where they fit. For each
   subproblem, identify the evidence needed, candidate methods, unknowns and the
   smallest experiment that could reject the approach. Do not merely find models
   that fit an already chosen pipeline.
2. **Independent challenger:** first receive the original request, outcomes and
   constraints, and form an alternative framing before reading the researcher's
   recommendation. Then challenge the decomposition itself: missing outcomes,
   unnecessary stages, alternative data sources, different units of work, simpler
   existing solutions and approaches outside the favored model family. Identify
   counterexamples and discriminating experiments. This is not just code review
   or validation of the selected tool list.
   Challenge with evidence and plausible alternatives, not novelty for its own sake
   or a requirement to benchmark every model family equally.
3. **Owning agent:** reconcile both reports into a decision record. For each
   challenge, record accepted, rejected with evidence, or unresolved with a bounded
   experiment. Revise the decomposition before implementation when warranted.
   Keep disagreement visible; agreement alone is not empirical validation.

The research record must contain outcomes and acceptance cases, alternative slices,
sources and prior evidence, proposed method per slice, challenge/response, deferred
capabilities and the evidence needed to select an approach. Proceed from already
specified outcomes without asking the user to confirm them again. Clarify only a
material unresolved preference or constraint; research and challenge are agent work.

For every selected evidence-producing stage, the next-step plan must also name its
durable output and existing format/adapter, provenance and invalidation boundary,
representative consumer queries, retention/deletion rules, and observability/tuning
controls. Assign owners, dependencies and acceptance evidence to these steps before
calling the slice implementation-ready. A model/extractor list or a reusable cache
key alone does not cover the data lifecycle. Distinguish a demonstrated omission
from an explicit dependency or owned deferral; correct the planning mechanism rather
than mandate the same model pipeline for every workload. For media, use the
[storage and query contract](../architecture/media-evidence-storage.md).

Before committing to a production design or tuning its capacity, compare plausible
approaches on a representative sample using end-to-end usefulness, misses, false
positives, correction effort, time and cost. Include failure cases and ordinary
negative examples. Permit bounded exploratory prototypes before selecting a design.
No measured winner means a provisional decision with explicit gaps, not “best.”
For an established approach, reuse its decision record while its assumptions hold;
new outcomes, repeated misses or a failed resource trial can reopen decomposition.

Choose representative sources by outcome-relevant context, not convenience proxies
such as duration alone. Record the evidence for the setting/activity stratum and
remaining uncertainty before using it to evaluate the requested outcome. Preserve
off-target examples as counterexamples where useful, but do not let their success
substitute for the intended setting. A source selected after inspecting its content
to guide the next implementation change is development data, not a newly independent
holdout; keep independently curated evaluation selection under its frozen protocol.

Bind acceptance to the evaluated source/group scope and profile version. A pilot
pass does not automatically admit the expanded collection; recheck individual
claims/groups as scope grows, since stable aggregate metrics can hide weak members.
Keep the prior decision as historical evidence if broader validation withholds it.
Candidate uncertainty is not monotonic: a new plausible alternative can weaken an
earlier assignment. Withholding an unqualified competing hypothesis does not prove
the remaining candidate uniquely correct. Preserve unresolved alternatives and
coverage limitations rather than manufacture certainty from a filtered candidate set.

### Inventory hardware during discovery

Use the [hardware latency, locality and data-gravity model](../reference/hardware-latency-locality.md)
to guide architecture and design. Know the difference between CPU-cache, RAM,
storage and network/service access; do not treat another idle CPU as equally close
to the input. Record hot working sets, actual bytes moved, cache state, fixed access
costs and bandwidth separately. Compare compute-near-data with staging a reusable
copy near compute, including model setup and result return. Repeated parsing,
hashing or index rebuilding still costs time when file data is already cached.

Enforce the design with `workload.py check-locality-fitness` and the workload's
actual implementation regressions. Prefer static fitness checks first, compile/type
checks next, then focused implementation tests, and finally runtime measurements for
facts those layers cannot establish. Missing evidence does not justify stopping a
qualified baseline. Historical latency tables teach scale; only applicable native
measurements justify deployment forecasts and limits.

Include a dated resource inventory in G1, before selecting a model/runtime route.
Start from `proxmox/inventory.txt`, local machine facts and read-only host/guest/
workload metadata. Enumerate CPUs, GPUs, TPUs/other accelerators, hardware decode,
memory, storage/data locality and interconnects, including pools without serving
endpoints. Map physical resources through passthrough/guest/container ownership;
do not count host, VM and pod views as independent capacity.

| Inventory field | Required evidence |
| --- | --- |
| Physical identity/topology | Host/pool/device, type/model, CPU/memory limits, bus/interconnect, guest/container mapping and inventory source |
| Observation/freshness | As-of time, method, observed versus historically listed state, offline/inaccessible/unverified gaps |
| Ownership and headroom | Current consumer/owner, reservations/leases, competing demand, memory/storage/network limits; idle is not permission |
| Runtime compatibility | Installed/available runtime/driver/compiler versions, supported formats/operators/precision and known host-fallback stages; unavailable checks stay explicit |
| Stage feasibility | Candidate fetch/decode/preparation/detection/pose/association/audio/publication placement, data-transfer costs and unresolved quality/readiness evidence |
| Next decision | Measured candidate, evidence-backed incompatibility, or owned readiness/deferred task with revisit trigger and required authorization |

Hardware widens the feasible choices and exposes constraints; it does not replace
outcome decomposition or justify running every candidate. Keep technical feasibility,
current availability and empirical end-to-end suitability separate. Review runtime
support and existing implementations before proposing custom ports. Refresh occupancy
and reservations before any later admitted test; discovery inventory cannot confer
future headroom or substitute for stage timings and quality evidence.

Include service/account constraints alongside physical pools: route, account or
workspace scope, concurrent-session/request limits, quotas, permissions, current
occupancy and the dated source of each limit. Separate computers do not inherently
provide independent service capacity, and recognition quality at a playback speed
does not establish parallel-worker eligibility. Conversely, a limit on one route
does not establish that the whole task cannot scale through another qualified route.
Respect the user's chosen route and existing reservations.

Distinguish service time, admission/lock wait and whole-batch barriers in actual-path
traces. Ten worker contexts waiting for inputs are not ten busy model workers. If
source staging dominates, test a bounded ready queue that overlaps the admitted
source reader with extraction instead of increasing model concurrency. Retain the
global read-rate limit, aggregate memory bound, source authority/hash checks,
disjoint claims and restart-safe adoption. Compare end-to-end durable output and
peer impact, including waiting and transfer, not just model-stage speed. Keep the
active qualified producer unchanged while preparing and reviewing this improvement.

Measure the actual stage costs before distributing work. Bound the possible
end-to-end gain from accelerating a stage, including startup, transfer and coordination
costs. An inexpensive preparation stage may offer negligible savings beside a slow
service stage. Record the measured reason for not assigning work to an inventoried
pool; this differs from omitting that pool or declaring it incompatible without evidence.

A serial service limit need not serialize independent local stages. Overlap useful
CPU preparation/enrichment or compatible-result reuse when dependencies and shared
budgets permit; measure its contribution to the full job rather than assume more
service sessions are necessary. Record reused versus newly computed units and their
scope/profile compatibility. Finishing a parallel stage early proves neither semantic
quality nor an improvement to completion time unless it reduces the critical path.

Verify bounds at the work-producing stage, not only at its output: retaining a
short interval does not prove that decoding or scanning stopped at that interval.
Check effective resource controls after runtime/model initialization and calls that
can reset them, with actual process/resource observations for the claimed bound.
An initial thread-setting call is not proof of continued enforcement, and a runtime's
configured thread count is not a measurement of simultaneously active threads.
Preserve failed qualification separately from useful diagnostic outputs; use a
bounded corrected run to demonstrate enforcement before making scaling claims.

Inventory the integration effort as well as the hardware: current service/device
owner, supported API/feed or existing-output reuse, model contract, data-source fit,
contention and transfer overhead. Compare an isolated worker, supported service/feed
reuse and any proposed temporary reassignment against the outcome. A feed carrying
video is not proof that its detector produces the required pose/action evidence.
If a proposal affects an incumbent service, make the affected recording/detection
coverage, duration, recovery checks and rollback concrete. Obtain required user and
service-owner approval before stopping it, changing its feed/configuration or
reassigning its hardware. Discovery permission covers investigation, not disruption.

The static repository inventory lists a Coral USB TPU on still-fawn's VM 108, but
on 2026-11-28 the user verified attachment to pumped-piglet USB and discovery
metadata reported enumeration on pumped-piglet/VM105. Preserve this discrepancy:
physical attachment, configured passthrough, active ownership and usable capacity
are separate facts. The listed AMD VAAPI capability likewise requires current
readiness evidence. Coral's official
[PoseNet implementation](https://github.com/google-coral/project-posenet) provides
Edge-TPU-optimized pose models; that repository is archived, so pinned runtime/model
readiness must be checked rather than assuming a current package works. Edge TPU
requires a compatible quantized, compiled model and supported operators; inspect
the [compiler/model constraints](https://www.coral.withgoogle.com/docs/edgetpu/models-intro/)
and CPU fallback. Do not presume arbitrary YOLO/pose models or tracking association
run on the TPU. A detector/pose stage may use it while association, decode and other
work remain on the host; measure the complete path before claiming acceleration.

Preserve device ownership during discovery. For the passed-through Coral, never
open/test it from the Proxmox host while a guest owns it; repository guidance warns
that this can corrupt device state. Inventory metadata is allowed, but claiming,
rebinding, resetting, installing runtimes or benchmarking is separate work. Test
only through the verified owning guest/container after its owner and resource gates
permit it. Use the repository's guest-exec helpers for K3s VMs, not direct VM SSH.

### Derive acceptance from the analysis outcome

For a new analytical capability, the researcher and implementation owner must
produce an acceptance matrix before calling the implementation slice ready.
Do this from the user's goal, existing product behavior, domain research and
representative source data; do not wait for the user to enumerate every filter,
time boundary or failure case. Infer useful questions and state assumptions. Ask
only when a material product preference cannot be resolved from that evidence.
Reuse an established matrix while its assumptions hold; scale this work to the
change instead of restarting discovery for a routine fix.

1. **Describe the useful answers.** Write representative questions users should be
   able to ask, and the answer they need: matching sources, exact moments, entities,
   comparisons, supporting evidence or an explicit unknown. Include broad discovery,
   one-entity filtering, attributes/context, outcomes and a meaningful conjunction
   where the domain supports them. Research domain-specific follow-on analyses;
   a tool list is not an outcome definition. Distinguish required acceptance for
   the requested scope, proposed follow-on capabilities and owned deferrals; do
   not make every plausible future question a prerequisite to the current slice.
2. **Decompose each question into claims and joins.** Identify actor/participant
   roles, action/state, time/space, attributes, context, outcomes and relationships.
   Derive reusable typed attributes, including modality-specific timing, reference
   frames, units and changing values where relevant. Consider non-speech events as
   well as transcript content when audio can answer the outcome. Define the unit
   that makes a conjunction true: the same event, transaction,
   subject, episode or a justified cross-event relationship. Mere presence in one
   file or time window does not establish the relationship. Separate observed
   measurements, inferred labels and contextual/evaluative judgments.
3. **Work backward to retained evidence.** For every answer field and predicate,
   identify sufficient evidence, existing results/formats, schema and provenance,
   required observations versus derived interpretations, uncertainty and coverage.
   Decide what is persisted during enrichment and what is a query-time join. Pin
   identity/time/coordinate semantics, versions and invalidation dependencies.
   A new concept may need explicit enrichment; a query must not silently create
   unavailable evidence. Record remaining evidence gaps with owners and tests.
   Measure coverage for the subjects/regions the outcome depends on, not just total
   frames, objects or processed intervals. Complete scanning can coexist with missing
   the target. A successful crop/tile rescue is feasibility evidence until evaluated
   over the relevant sequence; preserve input resolution, coordinate transforms,
   overlap deduplication and added inference cost. Reusing pixels avoids decoding,
   not necessarily model work. A shared activity/role does not transfer one reviewed
   identity to every participant performing it.
   For transformations as well as queries, record the minimum interpretable
   representation and which decisions must wait for its qualification, following
   the [dependency rule](#establish-interpretable-evidence-before-dependent-decisions).
4. **Specify positive and counterexample cases.** Define expected answers, bounds,
   participants and exclusions on a small representative fixture. Include a near
   miss that changes one condition at a time, an unknown/partial case and a
   correction/version case. Distinguish unknown, valid-negative and failed work.
   For judgments such as “poor technique,” declare a rubric and counterexamples;
   an observable correlate is not automatically the judgment. Qualifiers such as
   “lots,” “fast” or “struggles” need a declared measure, denominator/comparison
   scope and adjustable threshold or rubric; avoid a hidden universal cutoff.
   Include a context-changing counterexample when local practice, session rules or
   workflow conventions can alter the outcome. Store observed behavior, applicable
   rule/context and explicit adjudication separately, each with source and scope.
   A reviewed judgment for one moment does not establish exact boundaries, a formal
   result under another ruleset or a reusable behavior-to-outcome rule. Corrections
   invalidate dependent interpretations without rewriting the underlying observation.
5. **Make the operating contract executable.** Define quality/coverage, query
   latency/freshness and cost/storage budgets, retained-output lifecycle and
   observable execution boundaries. If stored-data-only or model-free retrieval
   is required, disable analytical inference/extraction access in acceptance tests,
   including cold caches and missing indexes. Include actual consumer-path reuse,
   failure recovery, current-access
   enforcement, safe controls and correction-driven result membership.
6. **Challenge and reconcile before selecting the next step.** The independent
   challenger tests missing analyses, unnecessary stages, simpler existing formats
   and false joins; the owner records accepted/rejected/unresolved findings and
   dependencies. Select a vertical slice that proves a useful answer from source
   evidence through persistence to query/readback, with explicit owned deferrals.
   An offline replay may close a reuse test while semantic/query gates remain open.

Use this record per representative analysis; logical field names below are a
planning template, not a universal database schema:

Mark a field not applicable with a reason when the analysis has no such dimension
(for example interactive latency, named participants or coordinates).

| Acceptance field | What the implementation owner must make concrete |
| --- | --- |
| Question and result | User-visible answer, source/moment/subject unit, fields returned and filter policy |
| Claims and relationships | Required roles, event scope, timing/geometry and conjunction semantics; observed versus inferred versus judged |
| Evidence and retained representation | Existing evidence/format to reuse, missing producer work, typed query fields, IDs/versions and storage/retention owner |
| Uncertainty and coverage | Unknown/negative/failed/stale behavior, denominator, held-out misses and unsupported claims |
| Query execution contract | Allowed reads/joins versus prohibited recomputation; cold-cache, missing-index and unavailable-concept behavior |
| Correctness fixtures | Positive result, near miss, wrong actor/event, missing evidence and context/rubric ambiguity as applicable |
| Change and lifecycle fixtures | Correction enters new filters and leaves old ones, versioned backfill, deletion/revocation, crash/restore and dependent-only invalidation |
| Measurements and completion | Quality and performance budgets, traces/receipts, source/PR, responsible owner, dependencies and implemented/verified/deferred state |

For action-oriented media this method should discover queries such as all sources
with an action, a particular person's action with playable bounds, a contextual
attribute, an outcome on the same event, and a reviewable technique pattern. For
cricket, bowling/batting intervals, leg/off direction, runs/dismissals and “fishing
and getting out” are worked instances. Their reusable lessons are interval semantics,
reference frames, nullable outcomes, contextual judgments and same-event participant
joins. Audio tone and “lots of cheering” illustrate timed attributes, overlapping
sources, synchronization and measured versus inferred qualities. These examples
do not require other analyses to implement cricket fields or pose/audio models.

When practical work reveals a missed criterion, trace which derivation step failed
and add a discriminating fixture or scoped guidance there. Verify the revised
method on a different representative analysis; copying the discovered domain's
checklist alone does not fix discovery. Keep this retrospective evidence-backed:
omitted, explicitly deferred and independently rejected steps are different cases.

Test completeness independently of successful matches. Change source versions
without editing stored events, with and without derived claims, in each implemented
query view. Account explicitly for stale/unknown work before filtering it out of
matching; preserve authorized scope and intentional lifecycle exclusions. Include
dependent linked events as well as the returned event. Full line/branch coverage
does not establish that these response contracts were exercised. The
[cricket S1 review](../reviews/cricket-s1-g5-review-20261128.md) records a concrete
failure and regression; it establishes synthetic mechanics, not media accuracy.

Keep processing coverage separate from event coverage. A saved response for every
scheduled window, repeated scene descriptions or zero proposals does not establish
that all actions were observed or that none occurred. Retain window/sample timing,
selection gaps and response provenance, then check event localization against
adequate reference evidence. Keep original-source identity separate from preparation
and answer generations: matching source metadata does not establish equal derived
bytes, and a changed preparation file alone does not prove changed source media.

Carry remaining required producer/storage/observability deliverables through the
[milestone record](implementation-stage-gates.md#carry-required-deliverables-across-slices).
Existing-evidence review tests usefulness and exposes gaps; it cannot by itself
complete a durable extraction stage. For that stage, include immutable selected
artifacts and manifests, observed source timing, restart/reuse and lifecycle checks
alongside timed OTel boundaries and measured resource/throughput baselines. Verify
bounded controls on the actual path before claiming tuning capability. A configured
telemetry module, stage-name log or synthetic trace is not that verification.

### Separate source agreement from independent support

When the outcome can be derived from qualified metadata, enumerate eligible current
native entities independently of model-job coverage. Join source, identity and
reviewed facts at their declared scope; retain explicit unknowns when support is
missing. A missing inference job should not suppress an otherwise supported
deterministic result. Preserve original observations and per-entity corrections;
capture facts about a carrier image do not automatically describe a depicted face.
Keep precision honest: a birth year alone does not establish an exact age on a
particular day.

Trace the origin of each agreeing value before treating agreement as corroboration.
An export, database field and embedded metadata can copy the same erroneous clock.
Retain owner disputes and provenance dependencies rather than outvoting them with
correlated copies. Consistency checks such as ordering within a qualified camera
file family can raise a review flag; an anomaly does not supply a replacement date
or new confirmed fact. Include shared-origin agreement and contradictory reviewed
anchors as counterexamples, not just mismatched-value fixtures.

For deterministic refreshes, compare the full effective output identity/content
digest on identical inputs and count semantic changes separately from provenance
updates, reused rows and unique affected sources. Zero changes on replay establish
idempotence, not correctness of the underlying evidence. Check the actual consumer
and independent stored totals. Measure source inspection, cache lookup, projection
and query stages separately: a cached replay is not an equivalent cold run, and a
faster indexed subquery is not the latency of the complete user request.

The [photo age-enrichment journal at ada80176](https://github.com/homeiac/home/blob/ada801760185538dff4cbd790990f15c5212a234/docs/experiments/life-stage-action/science-journal.md#deterministic-library-age-enrichment-november-29)
provides the implementation evidence for this refinement. It reports dispositions
for current native detections including those without a usable inference job,
withheld disputed chronology, identical-output replay and private consumer/SQL/
dashboard agreement without model calls. Those are owner-recorded results from
PR #307's private enrichment reader, not an independent revalidation here or a
claim of canonical publication, universal age accuracy or new inference capacity.

### Match readiness gates to the claim

Every gate identifies the claim it protects, minimum sufficient evidence, blocked
operations, responsible owner and an alternative path. Check evaluator capability
and evidence access during discovery/planning, before making them a hidden
prerequisite at implementation. A blocked semantic audit need not block a separately
admitted synthetic query, correction, cache or recovery contract test. Such tests
prove mechanics, not source truth, local accuracy, live authority or capacity.
Prefer a bounded deliverable that retires uncertainty over another broad design
review or an identical failed probe with unchanged capability.

For media evaluation, specify the observable modality, ordering/timestamps,
resolution, coverage/gaps and assessor needed by each claim. A reachable URL or
running player does not establish that an evaluator receives motion or audio.
Require sufficient independently assessed temporal/audio evidence, not one universal
streaming interface. Alternative representations need explicit authorization,
provenance and evidence-adequacy checks; sparse stills, transcripts or model agreement
alone cannot certify claims that need unobserved motion, sound or event relationships.
Source-capable annotators and engineering/scoring reviewers may be different roles.
Changing the reference protocol requires an explicit revision before scoring.

Specify operation side effects precisely. Logical read-only database access differs
from zero filesystem coordination changes: [SQLite WAL](https://sqlite.org/wal.html)
may require coordination files, while its [backup API](https://sqlite.org/backup.html)
provides consistent snapshots. Investigate a bounded authorized backup or an
operator-provided consistent export instead of treating all coordination as a data
write. This does not authorize live immutable-mode shortcuts, raw main-file copying,
permissions changes or service interruption. A stricter existing admission remains
binding until explicitly revised; never redefine an earlier failed check as passed.

Review the full executable helper, including code after synthetic tests. A sentinel
test of one function does not establish isolation for unrelated file reads or
logging. Record files/fields read, semantic values exposed to each evaluator and
outputs emitted as separate facts. Preserve failed versions and corrected receipts.
An independent custodian classifies affected source partitions as exposed, unexposed
or uncertain; absence of printed values alone cannot clear a holdout, and a parsed
metadata file does not automatically contaminate the entire library.

### Worked example: cricket highlights

The outcome is finding the right player's meaningful moments, with playable bounds
and easy corrections. That should expose a temporal visual understanding and event
localization problem, plus identity, outcome evidence and presentation. “Ask an LLM
to summarize each video” skips that decomposition. “Run pose on every video” would
also be a premature architecture choice.

| Outcome slice | Evidence and approaches to compare | Discriminating check |
| --- | --- | --- |
| Locate a delivery or shot | Existing clip structure; temporal event spotting; motion/pose; selected-frame VLM; audio cues | Long uncut recordings, quiet actions, camera pans and multiple deliveries |
| Attribute batting or bowling | Album rule, reviewed subject, track continuity and selected face evidence | Helmet, non-striker, another bowler and ambiguous crossings |
| Suggest four, six or dismissal | Visual outcome/aftermath, transcript/rules, umpire cues or targeted multimodal reasoning | Silent result, unsuccessful appeal, off-camera ball and shouted intention |
| Show a useful highlight | Evidence timestamps, configurable padding, full-original playback and manual bounds | User reaches and corrects the intended moment without searching the whole video |
| Reuse the moment in family stories | Shared occurrences and facts, date/life-stage joins, app interpretations | New story policy or identity correction reuses compatible observations |

Start the visual subproblems with established detection, pose, tracking and temporal
methods appropriate to the recording. Reuse available evidence/rules where sufficient.
Research event models when localization needs more than those primitives. Introduce
selected VLM analysis where a concrete residual ambiguity warrants it, or where
evidence suggests a simpler direct route. Language models may help with ambiguous
multimodal evidence or narration; they should not replace routine vision primitives
by default. Compare credible alternatives where the outcome tradeoff is unresolved.
Neither presence of an LLM endpoint nor spare CPU determines the slice. Choose the
smallest sufficient evidence path for each outcome, with correction and uncertainty
preserved. This is a research framing, not a claim that one stack has won locally.

### Reusable media capabilities after decomposition

For vision workloads, use the [shared evidence architecture](../architecture/shared-vision-evidence.md)
and [delivery gates](../plans/shared-vision-evidence.md). Life-stage-action is the
common interpretation model; cricket emphasizes temporal action/outcome, while pet
apps add individual-animal identity. Reuse compatible versioned evidence across
these consumers; each uses only the stages its outcome requires. The following is
a capability catalog, not a mandatory pipeline or a claim of deployment
or a change to the last measured VLM allocation.

Start with an existing-result inventory: native Immich faces, photo observations,
Waffles detections/crop embeddings, transcripts, frame samples and published scenes.
Record reusable versus missing data and exact source/model/extraction versions.
Select justified stages from the catalog, then map them to plausible CPU/GPU pools:

| Stage | Established baseline/candidates | Persist for reuse |
| --- | --- | --- |
| Decode and frame selection | Existing FFmpeg; PySceneDetect and OpenCV | Timestamped coverage/event frames, transforms and selection reasons |
| Person/animal/object detection | Existing YOLOv8n; qualified YOLO nano exports | Class/box/confidence, source pixels and profile |
| Pose and motion | YOLO pose or MediaPipe; OpenCV flow/edges | Joints with visibility, posture, motion features and uncertainty |
| Within-shot tracking | ByteTrack; optional BoT-SORT | Temporal associations; never treat track IDs as named people |
| Named identity | Existing Immich faces; reviewed pet gallery/classifier | Scoped identity assertions and their evidence, separate from detections |
| Encoding | Compatible existing CLIP; MobileCLIP/OpenCLIP candidates | Scene/crop/text vectors keyed by exact embedding space |
| Additional evidence or interpretation | Selected face recognition, speech/OCR and VLM work | Versioned outputs on missing or ambiguous evidence; cost measured per task |
| App enrichment | SQL/relations, text/vector retrieval and app rules | Life-stage, cricket or pet interpretations and durable corrections |

Primary sources and tool-specific constraints are linked in the architecture.
These candidates have upstream implementations; their local quality and cost must
be measured. Face recognition can itself run on CPU: its placement and escalation
frequency follow measured cost and evidence gaps, not a fixed GPU assumption.
Human pose, pet identity and cricket outcome are different tasks; do not substitute
one task's published accuracy for another's acceptance evidence.

Compute successful low-level evidence once per source/profile and reuse it across
apps. Persist frame/crop hashes, source PTS, model/export/preprocessing versions,
dependency IDs and output schema. Deduplicate concurrent app requests at a shared
claim authority. Keep retries fenced and successful partial stages reusable.
Identity or story-rule changes invalidate dependent interpretations, not pixels,
detections or compatible image vectors. An index rebuild must not re-encode media.

For photos, joints and object relations support visible posture and interaction;
date and identity evidence provide life stage. Still posture cannot prove motion
or an outcome. For video, retain periodic coverage alongside event-driven keyframes,
audit rejected windows, and preserve cuts/gaps in tracks. A cheap gate must not
silently eliminate helmeted subjects, subtle actions or silent wickets.

### Tune the evidence stages and retrieval separately

Choose one reviewed extraction/model profile before sweeping its concurrency.
Compare ONNX Runtime CPU and compatible OpenVINO/accelerator profiles with bounded
threads, processes, aggregate CPU, memory, decode and I/O. Include model warm-up,
transfers and downstream queue growth. Reuse the existing peer/lease and promotion
gates; opportunistic GPU batches must drain when the shared allowance disappears.
Published model-zoo speed is a candidate-selection hint, not fleet capacity evidence.

Measure coverage/quality alongside useful throughput: missed detections, joint
visibility, track switches, actor association, keyframe recall, pet false matches
and expensive calls avoided. Count new evidence, reuse and app publication separately.
One extraction reused by three apps is one extraction, even if it enables three
new app outputs. Frozen evaluation repeats remain separate from production progress.

Treat future pgvector work as four registered stages: encode, ingest, index-build
and query. Preserve the PostgreSQL/OpenLABEL authority and existing Parquet/DuckDB
projections. Start with an explicit encoder-space registry and exact retrieval;
add approximate search only after a measured need. Compare retrieval recall and
human relevance, filtered top-k completeness, latency, freshness and resource use.
Index tuning reuses vectors; encoder changes create a new versioned space.

Benchmark ingestion and retrieval together with canonical publication and incumbent
workloads. Record database CPU/I/O/memory, WAL/replica impact, bounded backfill
concurrency and index build allowance. Test owner/album/date filters and deletion
propagation. Keep the old serving generation until the replacement passes, and
roll back the read profile without replacing newer facts or corrections.

Use the architecture's [pgvector path](../architecture/shared-vision-evidence.md#pgvector-encoding-and-scaling-path)
for version checks, index candidates and migration rules. V00 records outcome
research, challenge and selection; V01–V07 are conditional implementation gates.
Current review/diagnosis commands do not automatically
implement these stages or admit their capacity.

## 1. Ingest and trace a job

```mermaid
flowchart LR
    In["Ingest asset + source version"] --> Q["Deduplicate and enqueue with trace context"]
    Q --> Claim["Claim eligible job with a lease"]
    Claim --> Stage["Trace fetch, decode and model stages"]
    Stage -->|Success| Write["Commit or publish once"]
    Stage -->|Retryable| Retry{"Attempts left?"}
    Retry -->|Yes| Q
    Retry -->|No| Skip["Record terminal failure; continue queue"]
    Write --> Verify["Read back verified output"]
    Stage -. "timed spans" .-> OT["OTel capture"]
    Verify -. "verified count" .-> Rate["Per-workload useful throughput"]
```

This is the adapter contract for new work. Propagate the parent context to a separate writer. A retry gets a fresh attempt span. Store trace and asset IDs in private evidence; export bounded metric labels. [Field dictionary](../reference/workload-telemetry.md)

### Required pipeline graph and execution waterfall

Deliver the [pipeline graph and execution waterfall](../reference/workload-trace-view.md)
as a discoverable executive-row drill-down. The left view is the selected pipeline's
stage/dependency DAG; the right is a selected video/clip/task/attempt's nested
execution spans on a shared time axis. Services and workers are attributes, not
replacement pipeline stages. Preserve the six-card/two-chart overview below.

Require real SDK context propagation across process/worker/publication boundaries,
intra-stage child spans, causal links for asynchronous attempts, visible fan-out,
fan-in, retries and errors, and honest unknown provider timing. Never manufacture
a synchronous chain or sum overlapping durations as end-to-end time. Acceptance
requires exact trace-ID served-backend readback **and** an expanded rendered
waterfall, plus stage-DAG relationship verification. An intake/export probe or
layout check alone cannot prove full-pipeline adoption; retain partial coverage
and missing views explicitly while authorized production continues.

### Required workload dashboard

Every workload must have a discoverable section in the shared dashboard or a linked
workload dashboard, including work that is not undergoing capacity tuning. Define
its scope, units, stage/state accounting, producer and dashboard owner during
planning. Deliver the reporting alongside the executing workload, and include its
direct URL in progress updates. A private journal, local OTel capture or historical
experiment panel does not establish current operational visibility.

Use the following overview contract and the required six-card/two-chart reference
layout checked by `check-dashboard-layout`. Reuse its geometry and visual structure,
not photo-specific counters or schemas.

**ETA always comes first.** Put the workload's ETA/time-to-finish card at the
top-left immediately below its heading, before scope or progress counts and before
backend graphs. Keep the card present for unknown, stale, blocked, completed and
not-applicable states, and show the reason rather than a fabricated duration.
State the estimate's scope, measurement window and assumptions. For a finite
candidate-review backfill, a clearly labeled recent-pace estimate may use unique
resolved candidates (verified refreshes plus confirmed skips); that measures
terminal disposition and must stay separate from useful-output throughput.
If only a subset is held, show a numeric runnable-queue ETA when its rate supports
one, alongside the held count. Exclude unknown repair time and label the scope;
do not suppress healthy-work ETA because a separate row needs review. A drained
runnable queue with held rows is not full-workload completion.

The executive overview must cover the complete registered workload inventory, not
only whichever producers currently export a convenient rate. For each workload/stage,
show who executes it (physical node/backend and native service/worker) and who owns
it (accountable workload owner), useful rate with native units/window, backlog,
state and observation age. Keep active, idle-on-empty, completed, blocked and stale
distinct. A completed queue with fresh native proof may show zero new production
without requiring a running extraction heartbeat; unavailable state remains unknown.
Do not hide a workload merely because its producer is stopped or its metric is missing.
Do not sum or visually equate unlike units such as photos, video seconds and reviewed
actions. Use explicit unit groupings and ownership/state detail alongside the overview.

Deterministically compare registered workloads with served executive entries and
fail acceptance on omissions, duplicate workload identity, missing ownership or
unit/state ambiguity. Validate the live inventory and rendered view as well as the
generator. This coverage check complements per-row layout and native accounting
checks; none alone proves useful execution or optimal utilization.

| Required view | Meaning and accounting |
| --- | --- |
| Scope and mode | Workload/run, stage, source/profile generation, eligible total and coverage; identify live queue, finite batch, evaluation or synthetic execution. Separate unknown eligibility and unprocessed scope. |
| Completed and reused | Durable stage completions and compatible reuse separately; label their unit and verification level. Show independently verified publication separately where required. Retries and replay are not new useful production. |
| Pending and running | Queued, running and prerequisite-blocked work by stage, with pause/drain/closed state. Include failed and withheld dispositions separately; do not silently remove them from the denominator. |
| Completion and coverage | State the denominator, whether the percentage means useful completion or terminal disposition, and whether the scope is partial. Missing/zero denominator means unavailable, not 100%. Never sum photos, minutes, frames, faces and highlights into one completion percentage. |
| Useful throughput and backend totals | Saved useful results per minute over a stated window and cumulative deduplicated totals, attributed to actual stage/backend. Show reuse, retries, evaluation and failed/withheld counts separately. Preserve valid-negative versus positive-result meaning. |
| Queue drain and finish objective | Remaining work, applicable combined useful rate, projection timestamp and assumptions. Reuse the shared completion-objective calculation for qualification comparisons. A paused, closed, zero-rate, stale or insufficiently measured run must show the actual state and an unavailable reason instead of a fabricated ETA. Distinguish terminal queue drain from useful-output completion. |
| Freshness and health | Producer observation age, last useful progress and declared freshness threshold; distinguish stale, missing, no progress and measured zero. An exporter heartbeat alone does not establish workload progress. |
| Allocation and tuning | Protected configured/reserved floors, desired and actual worker counts, request duty and momentary busy/in-flight occupancy separately; an idle slot is not a released reservation. Include peer reservations and baseline, tested, rejected and selected settings with before/after useful output, quality and latency/error evidence when tuning occurs. Preserve the original comparison window and receipt links. |

For continuous services, use their registered request units, outstanding work,
availability, latency/error/freshness objectives and useful service rate. Mark finite
completion percentage or drain ETA not applicable with a reason; do not invent a
backfill. For finite or development-only runs, retain the observed batch scope,
mode, finish time and last measurements as a clearly closed snapshot. Do not call
that a live production queue or publish synthetic counters into production series.
An unavailable metric remains visible with its reason and owned next step.

Read existing native checkpoints/receipts through workload adapters. Dashboards are
derived views, not another canonical store, inference trigger or semantic validator.
For media, frame extraction, joints/tracks, proposed events, reviewed interpretations
and canonical verified outputs are distinct stages; rendering a chart cannot close
their native-ID, OpenLABEL, quality or independent-readback gates. Export only
bounded metric labels and aggregate public evidence; retain source IDs privately.

Dashboard acceptance requires all of the following, scoped to the actual execution:

1. Check exporter/state accounting against the authoritative checkpoint or receipts,
   including reuse, failure/withholding, missing/stale data and scope reconciliation.
   Validate the queries/units and reuse existing generators and metrics where sound.
2. Publish through the existing reviewed GitOps path. Independently read back the
   served dashboard revision and datasource results, then inspect the rendered
   section for readable labels, units, status and no misleading no-data defaults.
3. Save timestamped source/deployment/dashboard revisions, exact queries and filters,
   observation windows, compared values and freshness in the experiment/checklist
   receipt. Show an actual progressing or honestly closed/blocked run; do not launch
   additional work merely to make a chart move. Provide the verified direct link.

Keep source implementation, local checks, dashboard deployment and live verification
as separate statuses. A failing or missing panel leaves dashboard acceptance open,
with owner and next action; it cannot be hidden by declaring the workload or its
tuning complete. This reporting requirement grants no additional media access,
inference, capacity, publication or deployment authority beyond the user's scope.

### Media publication gate

```mermaid
flowchart LR
    Fact["Effective correction and native evidence"] --> Owner{"Existing scene owned by another producer?"}
    Owner -->|Yes| Stop["Stop publication; reconcile explicitly"]
    Owner -->|No| Merge["Compose scene with the versioned vocabulary"]
    Merge --> Schema{"Valid OpenLABEL 1.0.0?"}
    Schema -->|No| Fix["Repair producer; retain last valid revision"]
    Schema -->|Yes| PG["Append PostgreSQL revision"]
    PG --> Read["Independent readback + producer manifest"]
    Read --> Check{"Run, digest, occurrence and relation endpoints match?"}
    Check -->|No| Fix
    Check -->|Yes| Quality["Evaluate meaning on reviewed examples"]
    Quality -->|Pass| Count["Count verified output in the trial"]
```

Declare `--output-kind media` at intake. The review command runs the shared checker when supplied the manifest, readback and pinned schema. Missing publication evidence prevents eligibility. Human corrections retain stable occurrence IDs across revisions. [Publication contract](../architecture/media-workload-contract.md)

### Nonmedia and service contracts

Nonmedia producers keep their existing native schema, IDs, authoritative store and
independent execution/readback path. Start with `--output-kind other` and a frozen
`--native-adapter`; missing native verification holds review. OpenLABEL remains the
media contract, not a universal content store. Service-only targets register real
service measurements and a frozen SLO objective; do not fabricate durable outputs
or a remaining-backfill count for a long-running service.

The [adapter contract](../reference/workload-adapter-contract.md) defines declarative
observers, native verification, attempt attribution and offline commands. Performance
JSON/SQLite evidence is derived; it must not become another canonical annotation or
content store. Semantic quality stays workload-owned and uses its production parser,
reviewed examples and saved rubric/results.

### Keep queue disposition separate from process occupancy

A durable `running` or `claimed` job records scheduler state; it does not prove a
worker is alive or advancing. Keep those rows in queue totals at the stated database
cutoff even when process telemetry is missing or stale. Withhold the unsupported
active-worker/CPU-busy measurement instead of reporting zero or removing claimed
work from the denominator. Only the authoritative reconciliation path may change
the job disposition after a crash or expired lease.

Use independent timestamps for queue snapshots, process observations and exporter
heartbeats. A fresh exporter cannot make an old process observation current. Require
fixtures where the process observer stops while SQL claims remain, the exporter
stops while metrics remain stored, and a closed run has verified process cleanup.
The first two must show unavailable current occupancy without losing queued work;
the last may report the verified closed-run zero, clearly scoped to that run.

Owners must use the served dashboard to choose and check their next action. Compare
the same panel queries with native state and scope before interpreting a discrepancy
as stopped workers, missing evidence or spare capacity; repair missing instrumentation
and verify the served values again. Dashboard publication alone does not close this
operational check.

## 2. Place the work

```mermaid
flowchart TD
    A["Agent receives a workload"] --> B["workload.py start --live"]
    B --> C["Discover inventory CPUs and accelerators, including pools without endpoints"]
    C --> Stages["Map every stage to every plausible pool"]
    Stages --> D{"Backlog and measured headroom on this pool?"}
    D -->|Unknown| Probe["Bounded readiness and quality probe"]
    Probe --> D
    D -->|No| Other["Record pool constraint and evaluate other pools"]
    Other --> Stages
    D -->|Yes| F["Select measured ceiling after peer reservations"]
    F --> G["Freeze input cohort, baseline rate and peer budgets"]
    G --> H["Run matched quality check on candidate and baseline"]
    H -->|Pass| I["Owner runs the canary alongside baseline workers"]
    H -->|Fail| J["Record this stage and pool result; evaluate remaining candidates"]
```

`start --live` discovers registered routes and their peers. Complete the fleet discovery below before choosing an allocation. For each ready candidate, select the measured shared allowance after active and scheduled reservations. Sweep downward, repeat in reverse order, and choose the fewest workers within 5% of the fastest repeatable qualifying rate. [Operating policy](../runbooks/shared-indexer-tuning.md) · [Agent commands and coverage format](../guides/shared-workload-agent.md)

### Discover capacity beyond the current routes

**Start during discovery and refresh whenever queued work remains and the user asks to scale, tune or find spare capacity.** Use the [G1 inventory contract](#inventory-hardware-during-discovery), `proxmox/inventory.txt`, the local Mac and currently observed guests and pods. Enumerate physical CPU pools and accelerators, including nodes without a model endpoint. Map fetch, decode, preview, inference, transcription, OCR and publication stages as applicable. Deduplicate host, VM and pod capacity and identify shared memory, storage and network dependencies.

Use the existing `scripts/perf/plan-compute-trials.py POLICY --inventory` to expand stage-by-pool candidates. The policy must include the Mac CPU and accelerators and point `proxmox_inventory` at the repository inventory so newly listed physical CPUs receive rows. Every missing row of evidence gets an owned readiness task under the applicable authorization/gate; inventory output itself does not authorize device-opening tests. Record each candidate's next action, owner and evidence in the workload checklist.

Occupied GPU slots establish that pool's current allowance. Continue with independent CPU pools or other devices. CPU inference, a different model and CPU preparation each require their own measured result. A CPU can contribute useful parallel throughput even when its individual request takes longer. Measure added verified output and reduced queue drain time after transfer, startup and peer costs. Different models or quantizations must pass the same reviewed quality checks.

A missing endpoint calls for a bounded readiness check of model fit, available runtime, source access, CPU/memory limits and peer demand. Use existing deployment and queue paths for a canary when feasible. Preserve baseline workers. An offline host or a blocked provisioning dependency gets concrete evidence, a next action and a revisit date. Keep other pools moving when a constraint applies to only one pool.

### Completion gate for a scaling investigation

The workload checklist must account for every plausible stage and inventoried pool. Each row ends with a measured result, a specific incompatibility or a bounded deferral with owner and revisit trigger. Include input/model/prompt versions, elapsed time, quality, useful throughput, transfer costs and peer impact. Historical results expire when the workload or backend profile changes.

**“GPU full” and “CPU probably slow” leave discovery open.** Close a CPU candidate using a timed, quality-checked sample or a demonstrated constraint such as insufficient available memory or an offline host. A saturated GPU and an untested still-fawn CPU means the next action is a still-fawn readiness probe. If CPU inference fails to add useful throughput, record that result and check CPU preparation only where stage timings predict an improvement.

The route graph and `workload.py review` do not currently enforce fleet coverage. The operator records and checks this completion gate alongside the machine decision. An `eligible` result on one pool approves only that measured scope.

### Coordinate chats before changing shared capacity

When the user authorizes coordination, identify the chats already operating each pool and exchange aggregate status before starting a trial. Record one actuator owner per physical pool, the protected allocation, scheduled reservations, current experiment, expiry and rollback setting. A serving pool and its underlying CPU, memory and device share the same accounting. Readiness and independent evidence review can proceed under separate owners. Only the actuator owner launches, stops or resizes trial inference on that pool.

For a handoff, the outgoing owner stops new submissions, drains in-flight requests, verifies process/port/lock cleanup and reports the last effective allocation. The incoming owner acknowledges ownership and collects a clean baseline after the previous trial drains. Keep immutable run settings and closed measurement windows. Conflicting owners or expired ownership hold the affected trial. Other independent pools can continue after their own checks.

Use authorized chat messages for results and ownership. Keep images, raw answers and account readings in private storage. Share aggregate scores and repository references where sufficient. If automatic review rejects a payload, record the failure and use a permitted reduced payload. Ownership remains unconfirmed until the receiving chat acknowledges it.

### Use total remaining completion time as the job objective

For finite work, compare one fixed remaining-work snapshot at the combined useful
production rate of every backend serving the same workload and unit. The target is
less time to finish the whole backfill, after material preparation/transfer/startup
costs, while quality and distinct-peer budgets pass. A faster model call, a passing
peer budget, an additional busy worker or a replay completion is not that outcome.

Run `completion_objective.py OBJECTIVE --at-ns CUTOFF`, or `workload.py
project-completion`, on the adapter's saved version-1 objective. The same pure
function feeds `qualify-capacity`; do not add a dashboard-specific promotion
calculator. Keep observed checkpoint throughput separate from independently read
back canonical publication. Missing verification, zero added-backend production or
no projected time reduction holds candidate review. The projection reports the
fixed work, both durations/rates, finish-time delta and evidence hash.

Capture adjacent baseline/trial/recovery controls and predeclare reverse repeats.
Before cost trials, verify the actual metadata, source-version and access-binding
path on bounded representative inputs; an assumed API field is not readiness.
Reuse an existing authoritative metadata seam before proposing endpoint changes.
Measure metadata/access checks separately from preview/transfer work, since those
checks may dominate a proposed optimization. Read-only diagnostic selection must not
reserve or mutate production queue entries merely to obtain a sample; test concurrent
selection and crash behavior before execution. Freeze native outcomes and source
receipts at each report cutoff so replay cannot silently observe later state.
Count only new useful completions in the declared window; earlier completions and
reused outputs cannot manufacture an increment's production gain.
If a no-increment control also slows, retain the observed stop but do not claim the
increment caused it. Investigate placement, mode/profile, input difficulty and
retained-stage reuse. Never repeat controls until a favorable one passes, replace
the anchor with the slowest sample, or interpret a wall-clock deadline as a complete
sampled window. Preserve every failed, partial and unmeasured arm distinctly.

### Complete the requested tuning outcome

#### Memory pressure is a warning, not a stop condition

**Do not stop or reduce authorized workers merely because memory pressure rises,
swap activity increases or a pressure indicator changes state.** These signals
describe resource conditions; they do not establish workload failure. Useful work
may continue under memory pressure. Do not substitute a conservative pressure alarm
for the user's instruction to start high and measure actual results.

Observe useful throughput, completion latency, allocation/OOM failures, repeated
crashes, lost progress and actual protected-workload outcomes. Stop or step down
the experimental increment for demonstrated failures or breached explicit workload
budgets, not pressure alone. Budgets here mean measured service/outcome limits such as latency, errors or lost
progress, not a pressure or swap threshold renamed as a budget. Preserve incumbent
allocations and existing hard resource, time and source-access bounds; this rule
does not authorize changing them.
Distinguish an application bug from resource failure before blaming concurrency.

Declare warning and intervention conditions separately in the effective controller
profile and dashboard. Memory-pressure and swap counters remain valuable diagnostic
series, but must not be wired to an unconditional kill/step-down rule. Record policy
changes and their effective time. A trial stopped by an old pressure-only guard is
inconclusive about stability at that worker count; do not report it as crashing,
rejected capacity or proof that a smaller worker count is necessary. Preserve that
receipt rather than retroactively qualifying it under the revised policy.

#### Enforce protected floors before actuation

Every actuator, including a temporary release-swap or pacing helper, must enforce
the existing [capacity contract](../reference/capacity-trial-registration.md)
before creating a pause marker, draining requests or touching a service. Freeze
original per-workload, per-backend allocation floors from deployed settings and
acknowledged owner reservations, including full/limited request duty and scheduled
lanes. Record current busy/idle occupancy separately. Idle observations do not lower
protected allocation; `observed_idle` is not permission to erase a reservation.
Worker-count equality alone is insufficient if pacing reduces protected request duty.

Require an independently drainable experimental increment. Check the complete
candidate, control, rollback and pacing plans against the frozen floor, including
their intermediate transitions. Reject any plan that restarts, resizes or throttles
protected workers to obtain a measurement. Missing or changed floor evidence holds
the experiment. A separately authorized production repair/reconfiguration is a
different operation and cannot be disguised as a capacity trial.

Make these assertions executable in the actuator's tests, with side effects spied
or disabled; a checklist or guard after the first mutation is insufficient:

| Regression | Required result before any side effect |
| --- | --- |
| Configured/reserved RTX workers = 3 at full duty; observed busy = 0 | Reject baseline 0, baseline 1 and throttled baseline 3; retain configured floor and separate occupancy |
| Candidate/control/rollback preserves final counts but pauses or restarts a protected worker in transit | Reject before pause-marker creation or service mutation |
| Experimental increment cannot drain without stopping protected workers | Hold; do not use the baseline as the experimental increment |
| Fresh measured surplus is zero | Keep the full baseline running and measure it; no forced trial or fabricated spare capacity |
| Valid descending/reverse-repeat plan | Start with the highest measured surplus after all reservations, then step down only the increment; reverse repeats preserve the same floor and duty |

Observed protected-workload failures or breached outcome budgets can hold or roll
back added demand; memory-pressure or swap signals alone cannot. A budget breach does not
authorize withdrawing protected workers. Runs that departed from the protected
baseline remain diagnostic and ineligible for selected-capacity or speedup claims.
Record restoration and a fresh complete baseline window separately. These are
required actuator acceptance tests, not a claim that every existing helper already
implements them; registration/offline qualification does not itself actuate capacity.

A readiness probe or single correct answer starts qualification. To select a setting, measure the shared allowance after peer reservations and system demand, use an aggregate CPU quota as well as thread/context limits, then test from that ceiling downward. Keep input, model, prompt and quality cohort fixed within comparisons. Test the same applicable quality baseline when comparing combined and separate calls. Parsing success alone does not establish workload correctness; visual tasks also require correct actor/action attribution.

Reuse production clients, parsers and validators in the trial harness. Check saved-response replay first, including accepted fenced JSON and null/withheld responses. Correct an adapter mismatch before repeating its immutable candidate, and preserve the failed diagnostic receipt.

Check whether pending items can reach the measured stage. A nonzero queue with zero in-flight requests can be blocked in decoding or another prerequisite. Inspect bounded recent attempts and classify failures before treating the queue as runnable inference demand. Preserve scheduled reservations even when the current items are ineligible. Record independent pre-existing failures separately from trial regressions; do not repair or restart a peer merely to make the capacity experiment pass.

Record invalid model responses as failed cohort cases and continue the remaining frozen inputs. A parser exception must not silently truncate a quality denominator or retry indefinitely. A safety or workload-budget stop can end the arm early; label that quality sample partial and exclude unfinished requests. Review complete clauses, including actor and object, rather than accepting a valid verb alone.

Use equal warmed windows, fresh caller-attributed outputs, peer latency/error limits and workload-owned reviewed quality scores. Repeat qualifying candidates in reverse order and apply the existing 5% selection rule. Compare total useful throughput within the same workload and units, including the continuing GPU workers and CPU increment. Group backends of one workload before evaluating its throughput and latency/error budgets. A backend rate decrease is diagnostic evidence and can coexist with a qualifying total gain. Preserve explicitly reserved worker allocations. Apply a per-backend rate floor only when an existing service requirement or user instruction establishes it. Protect distinct workloads separately against their own budgets. Exclude retries, cached benchmark repeats and withheld outputs from new verified output. Include abstentions and failures in quality denominators.

For a request covering several pools, keep each requested pool visible until measured acceptance, tested rejection or a specifically scoped evidence gap. A failed two-thread probe leaves other admissible settings open. A candidate that loses quality or total throughput is rejected, followed by cleanup and verified peer recovery. If no added allocation qualifies, retain the last proven setup (including zero extra workers) with tested bounds and reasons. If the user requests consolidation, report the best supported measured configuration and list unrun settings as unmeasured; do not claim a global optimum. Changed workload mix or external interference requires a new baseline.

Tuning completion requires a per-backend before/after record with original, tested, rejected and selected allocations, quality scores, total throughput, timestamps and receipt references. Update the experiment journal and checklist, commit/push the result, let Flux publish the dashboard, and independently read back the served panel values. Keep implementation, local tests, deployment and live verification distinct. An actual external blocker needs concrete evidence and a recorded next action.

## 3. Trace the bottleneck

```mermaid
flowchart TD
    A["Verify the drop in durable completions"] --> B["Close one workload, host and run window"]
    B --> C["Compare time in queue, fetch, model and write"]
    C --> D{"What does the evidence support?"}
    D -->|Slow successful claim and large sort| E["Test indexed ready FIFO"]
    D -->|Model dominates and device busy without worker| F["Identify co-tenant; test isolated placement"]
    D -->|Ambiguous| G["Collect the requested plan, worker profile or device sample"]
    G --> B
    E --> H["Seal the proposed fix and acceptance gates"]
    F --> H
    H --> I["Run the trial; open outcome evidence afterwards"]
```

These are the two implemented diagnosis rules. Throughput, utilization and a model input-time fraction alone cannot identify a causal hardware bottleneck. Without matched stage/device/co-tenant evidence, return unknown/insufficient attribution and request the missing probe. A GPU sample alone cannot identify the competing process. In the Waffles replays, the indexed SELECT fell from 1,662 to 0.286 ms. Metal delivered 345 → 627 → 375 photos/min across busy, isolated and restored phases. [Receipts and replay commands](../experiments/waffles/otel-replay/README.md)

## 4. Tune live and scale

```mermaid
flowchart TD
    A["workload.py review"] --> B{"Valid stage, trace and metric fields?"}
    B -->|No| X["Correct exporter or capture; check again"]
    B -->|Yes| C{"Baseline and trial comparison supplied?"}
    C -->|No| O["observe_only"]
    C -->|Yes| D{"What happened across all affected callers?"}
    D -->|Measured loss or quality failure| R["rollback: owner removes the increment"]
    D -->|Missing peer or incomparable windows| H["hold: keep baseline and collect evidence"]
    D -->|Budgets pass| T{"Verified whole-workload objective improves?"}
    T -->|Missing readback or incomparable objective| H
    T -->|Supported improvement| E["eligible evidence: repeats and owner execution gates remain"]
    E -->|Confirmed| P["Owner promotes; persist the new baseline"]
    E -->|Failed| R
    P --> J["Journal settings, per-workload rates, quality and final state"]
    R --> J
    P -->|Workload mix changes| N["Re-census callers and requalify the allocation"]
```

The CLI does not actuate capacity. `qualify-capacity` is an offline evidence path
and still returns `not_admitted`, `proceed=false`: ordered phase/repetition,
independent fresh-evaluation and actual lease/dispatch gates remain required.
`capacity_budget_review` passing is not `candidate_review` passing or promotion.
The one-increment `compute_feedback.Controller`, diagnosis rules and maximum-first
capacity registration have distinct authority; do not present one as the other.

Compare each workload in its own units. For media producers, run `verify-media` against an independent PostgreSQL readback and check the reviewed output separately. The review command emits decisions. The owning supervisor changes capacity. [Telemetry fields](../reference/workload-telemetry.md) · [C4 architecture](../architecture/distributed-ai-workloads.md) · [Adapter inputs](../../scripts/perf/otel-diagnosis.md)

For the remaining Cricket integration, use the
[implementation plan](../plans/cricket-shared-workload-implementation.md),
[design](../architecture/cricket-shared-workload-design.md), and
[completion/verification checklist](../plans/cricket-shared-workload-checklist.md).
The checklist separates merged code, local tests, deployment and live evidence.
