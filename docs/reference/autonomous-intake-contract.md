# Autonomous intake contract (version 1)

`check_autonomous_intake(contract, observations, at_ns)` / `workload.py check-autonomous-intake --contract FILE --observations FILE --at-ns INTEGER`.

This separate offline acceptance layer complements `check-persistent-worker`. Lifecycle survival can prove that assigned work finishes without proving that subsequent work is discovered and assigned. This check requires beyond-assignment native intake and current dispatch liveness. It executes nothing, grants no access, and does not pause the working baseline on missing evidence. Native adapters/reviewers remain responsible for authentic observations, complete queues, actual service/config application and correct eligibility. Passing fabricated fixtures is not production qualification.

All references are `{path,sha256}` to local digest-bound JSON or source files. Every evidence record/event carries exact binding fields: workload_id, host_id, deployment_id, service_id, dispatcher_id, queue_id, source_id and `artifact_sha256:{kind:digest}`. Host identity is stable native machine identity; dispatcher instance identity must include native birth/boot identity, not a reusable PID alone.

## Contract and pinned configuration

Contract: version 1; scope ongoing_production; nonempty binding IDs; positive max_observation_age_ns; artifacts with unique kinds including source, config, dispatcher. Extra wrappers/profile files may be included and become part of every binding. Config JSON contains an `intake` object:

- mode continuous; agent_assignment_required false.
- positive integer poll_interval_ns and worker_slots.
- positive max_intake_delay_ns, used when eligible backlog and free capacity coexist without an evidenced hold. This is a declared native liveness expectation, not a new worker runtime expiry or chat renewal. It must describe the actual dispatcher configuration.
- retry_max_attempts and retry_max_elapsed_ns, for bounded native retry.
- optional budgets map: ID → `{unit,limit}` with positive finite limit.
- optional protected_outcomes map: ID → `{metric,unit,maximum}`.

The checker has no hardcoded capacity, polling or job-duration ceiling. Actual policy limits need their own evidence-backed production-limits check. Source/config/dispatcher changes invalidate qualification binding. An unchanged deployment does not need periodic disconnect tests merely because wall time advanced.

## Qualification

Observations has `qualification` and `current` file references. Qualification is bound and has observed_ns. The seven nested events below each carry full binding, observed_ns and instance_id where relevant. All events are nonnegative and at or before the qualification observation, which is at or before at_ns; there is no arbitrary historical qualification expiry.

Ordered events: before < disconnect < opportunity < discovery < claim < commit. The qualification observations use the same native dispatcher instance. A later current native instance may differ after a legitimate same-deployment supervisor restart; persistent-worker/reboot checks establish that separate lifecycle property.

- before: management_session_id, management_session_present true, preloaded_job_ids unique list. The list may be empty. It is the entire assignment set before disconnect, not only the currently running subset.
- disconnect: same management_session_id, state absent.
- opportunity: released_job_ids subset of the original assignment set; active_job_ids disjoint from released; positive available_slots; available_slots + active-job count equals pinned worker_slots. A free configured slot is sufficient; the entire old cohort must NOT finish. Other old jobs may still be active.
- discovery: job_id outside both original assignments and currently active opportunity jobs; source_version; origin native_inventory; eligible true; assigned false. This is a fresh native eligibility/unassigned observation, not a requirement that the underlying job was created after disconnect. Previously existing backlog can qualify.
- claim: same job/source_version; origin native_queue; assignment_actor equal dispatcher_id; claimed after native opportunity/discovery.
- commit: same job/source_version; durability committed; output_sha256 64 lowercase hex characters; after claim.
- management_absent: same management_session_id; state continuously_absent; start_ns equals disconnect observed_ns; observed_ns at/after commit. This binds the no-agent interval rather than inferring it from a final missing process.

The key counterexample fails: all durable commits belong to the original preloaded set, even if workers survive restart and their service remains alive. Native queue claim and commit lineage must demonstrate new intake.

## Current liveness

Current carries binding, observed_ns, queue_observed_ns, service_observed_ns, native instance_id, unique eligible_job_ids (currently eligible, unassigned backlog), unique active_job_ids, state, and when needed intake_state. All three clocks must be fresh at at_ns; component clocks cannot be later than wrapper observed_ns. Current observed_ns is at/after qualification observed_ns. Eligible and active sets must be disjoint; active count cannot exceed pinned slots.

State: active, idle, polling, retry, held. Awaiting-agent/unknown states fail even if the process is alive. Idle requires no eligible backlog and no active jobs; active requires native claim evidence. An `active_claims` reference carries fresh binding, instance_id, origin native_queue and exactly the active job IDs. These are claims/reservations, not proof of CPU occupancy or useful progress; execution and persistence checks retain those separate obligations.

Whenever free slots coexist with eligible backlog, a `continuation` reference is required EVEN IF some jobs are active. When the queue is empty and no jobs run, a native poll is still required so later work does not depend on a new chat. When all slots are occupied by native claims, this check needs no artificial poll proof for those slots.

Continuation: fresh binding/observed_ns; same current instance_id; owner native_dispatcher; affected_job_ids exactly the eligible backlog; integer next_check_ns between at_ns and observed_ns + poll_interval_ns. action equals current intake_state and is polling/retry/held. Empty queues only permit polling.

For non-held backlog, current provides oldest_unclaimed_eligible_ns and free_slot_since_ns, each no later than its respective native queue/service observation. Stall age is `at_ns - max(oldest_unclaimed_eligible_ns, free_slot_since_ns)` and must not exceed pinned max_intake_delay_ns. Polling does not reset either clock. This avoids both indefinite polling with eligible work and penalizing ordinary queue wait while all slots were occupied. The native adapter must derive these persisted clocks, not stamp them afresh at each observation.

Retry additionally has reason timeout/connection_error/service_unavailable; positive attempt <= configured retry_max_attempts; retry_started_ns; elapsed through at_ns <= configured retry_max_elapsed_ns. Access denial cannot be converted into retry, and retrying does not erase stalled intake.

Held continuations have an independently fresh `measurement` reference with full binding and affected_job_ids exactly equal the held backlog:

- budget: wait.budget_id selects pinned budget; measurement has matching budget_id/unit and used >= pinned positive limit.
- protected_outcome: wait.peer_id selects pinned peer contract; measurement has matching peer_id/metric/unit and value > pinned maximum.
- access_denied: integer native_status 401 or 403.
- source_unavailable: integer native_status 500–599.

All measured values are finite nonnegative numbers, not booleans. Native holds still require a scheduled bounded recheck. An agent assignment, chat expiry, unexplained process idleness, or arbitrary copied threshold cannot substitute for these facts. These receipt checks do not themselves verify source authority or authenticity; those remain native adapter and independent review obligations.
