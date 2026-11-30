# Deterministic execution and dashboard checks

Use the existing shared CLI before reporting a workload or swarm as running and
before accepting a workload dashboard. These checks are read-only and exit **2**
on failure, **0** with a JSON result on success. They never launch workers, extend
resource windows or grant publication authority.

```bash
python3 scripts/perf/workload.py check-execution \
  --contract /absolute/private/contract.json \
  --observations /absolute/private/observations.json \
  --at-ns 1796025000000000000 --require-running

python3 scripts/perf/workload.py check-dashboard-layout \
  --dashboard /absolute/private/served-dashboard.json \
  --row-title 'Video processing · household library temporal evidence'
```

Use an actual current cutoff, not the illustrative timestamp above. Preserve the
command's input digests, cutoff, exit status and output in the workload's existing
receipt archive. Do not publish private paths or payloads. Run the same checks on
every child agent's workload; listing only the successful child is not swarm review.

## Execution contract and adapter receipts

The contract JSON has `version: 1` and a nonempty `members` array. Each member has:

| Field | Required meaning |
| --- | --- |
| `id`, `run_id` | Unique swarm member and exact active generation; no old-run substitution |
| `owner`, `resource_owner` | Acknowledged implementation and resource owners |
| `requested_workers` | Positive requested starting concurrency |
| `max_observation_age_ns` | Positive freshness allowance fixed before checking |
| `window` | Integer `start_ns < renewal_review_ns <= latest_dispatch_ns < hard_end_ns` |
| `artifacts` | Entries with unique `kind`, absolute `path`, exact `sha256`; include `runtime`, `launcher`, `session` and any additional model/config artifacts |
| `protected_floors` | Entries with `id`, nonnegative integer `workers`, integer `duty_percent` from 0 to 100; configured duty, not observed busy count |

The observations JSON has `members`, exactly one entry per contract member with
`id`, absolute `path` and `sha256` pointing to its adapter-generated JSON receipt.
All referenced bytes are rehashed before use. A member receipt contains:

| Field | Required meaning |
| --- | --- |
| `member_id`, `run_id`, `observed_ns` | Exact member, generation and receipt assembly time |
| `artifact_sha256` | Exact kind-to-digest mapping of the runtime/launcher/session and other artifacts that produced this generation, matching the contract |
| `process_observed_ns`, `queue_observed_ns`, `floors_observed_ns` | Independent observation clocks; a fresh wrapper cannot freshen old process or floor evidence |
| `dispatched_ns` | Actual launch time within the declared start/latest-dispatch bounds when workers have launched |
| `state` | `staging`, `running`, `blocked` or `closed` |
| `policy` | Exactly `{"memory_pressure":"warning","swap":"warning"}` for these signals; other resource controls remain separate |
| `launched_workers`, `active_workers` | Nonnegative observed counts; active may be null when unavailable, never replaced with zero |
| `ready_backlog` | Nonnegative count of eligible ready work |
| `queue` | `total` and `states` mapping whose nonnegative counts sum to total, retaining durable running claims even if process observation is unknown |
| `protected_floors` | Current independently observed configured worker/duty values, same entry shape as contract |
| `adjustment` | Required for a running launch below requested count: `reason` is `input_unavailable`, `measured_stepdown` or `remaining_work`, plus hash-bound `evidence` (`path`, `sha256`) |
| `continuation` | Required once renewal review is due with ready backlog: `action` is `renew`, `handoff` or `hold`, exact resource `owner`, and hash-bound decision `evidence` |
| `stop_reason` | If present, cannot classify memory pressure/swap alone as a stop |

Adjustment and continuation evidence is JSON with matching `member_id`, `run_id`,
`action`, an `observed_ns` within this window and cutoff, and a typed `basis`.
Allowed bases are input unavailability, remaining work, allocation failure, OOM,
repeated crashes, lost progress, protected outcome failure, source I/O guard,
named peer demand or renewed resource budget (snake_case values in the checker).
Continuation additionally names the matching resource `owner`. A pressure-only
decision cannot pass by relabeling its action as measured stepdown. The underlying
outcome evidence still needs the workload's independent validation; this is a
typed binding check, not causal inference from arbitrary JSON.

`--require-running` fails on a stopped, merely staged or unknown-occupancy member.
Without it, a closed receipt can pass only with verified zero active workers; that
pass does not mean production is running. Missing members, changed artifacts, stale
or future observations, reduced protected floors, missing renewal decisions and
queue undercounting fail with stable `execution:` error codes.

**Adapters must derive these fields from actual runtime, queue, control and process
evidence.** File hashes prevent drift, not fabricated assertions. A structural pass
does not independently prove remote process identity, resource authorization,
semantic quality, current access or native output publication. Bind this checker to
the real runner's preflight/monitor/restart path and retain the workload's existing
native-output, cleanup and quality checks. Until an adapter invokes it on actual
receipts, report adoption as open; synthetic test success is not live enforcement.

## Exact dashboard layout

The checker accepts dashboard JSON or the Grafana API `dashboard` envelope, and
expanded or nested rows. Each named workload requires this layout:

1. One row heading.
2. Six equal-height stat cards filling 24 columns at widths of four, immediately
   below it: complete/reused; queued/running; stage completion; failed/withheld;
   time to drain; last progress.
3. Two equal-height, 12-column time-series charts immediately below the cards:
   results saved per minute by backend; results saved by backend.

Minor title variants for durable progress and queued/blocked work are accepted;
the semantic order, panel types and geometry are not optional. Extra diagnostic
panels may follow. Mini rows are not substitutes. Test every required workload row
from an explicit inventory, not only the one that already conforms. After source
checks, run against the **served** JSON and compare an actual browser render with
the user's reference for readability, labels, legends and meaningful unavailable
states. Also verify native counts and datasource queries. Layout success alone
cannot certify these other acceptance claims.

## Regression checks

The [video receipt adapter](../../scripts/perf/video_execution_adapter.py) maps the
existing library video coordinator, latest attempt, report-config binding, process
and cleanup receipts into the execution check. Supply explicit current queue,
floor, policy, backlog and runtime-pin observations; missing dependencies return
`unknown`, not invented success. It reads supplied JSON only and creates a new
private receipt directory. The module header documents its CLI and schema. Its
single-member output can be included in the manager's complete swarm observation
manifest; it does not replace that complete-member check.

## Agent-independent production check

```bash
python3 scripts/perf/workload.py check-persistent-worker \
  --contract /absolute/private/production-contract.json \
  --observations /absolute/private/native-observations.json \
  --at-ns CURRENT_CUTOFF_NS
```

This separate acceptance check is required for continuing production, in addition
to current execution/accounting checks. It does not install a service, authorize an
allocation or turn an expired finite trial into an ongoing grant. A finite diagnostic
cannot pass as production. See the
[production supervision requirement](../methodology/distributed-ai-performance.md#run-production-without-an-active-codex-session).

The [persistent-worker receipt contract](persistent-worker-contract.md) specifies
exact deployment, policy, native-instance and queue/checkpoint bindings. It requires
actual ordered disconnect/restart observations and post-event durable commits;
configuration assertions and count-only claims cannot substitute for that evidence.
Known temporary dependencies and symlinks into temporary storage fail. Native
adapters must also verify the target storage is persistent and output hashes match
actual bytes. A pass establishes supplied evidence consistency, not OS truth,
authorization or deployed independence without the corresponding observations.

## Reboot-recovery check

```bash
python3 scripts/perf/workload.py check-reboot-recovery \
  --contract /absolute/private/reboot-contract.json \
  --observations /absolute/private/boot-observations.json \
  --at-ns CURRENT_CUTOFF_NS
```

The [reboot receipt contract](worker-reboot-contract.md) adds host and boot identity,
native boot-domain startup, dependency readiness, checkpoint and cumulative-budget
continuity. Same-boot process restart, manual-login startup, wrong host/service,
old-instance evidence, accounting resets or repeated completed work fail. This is
separate from management-session independence: a login-scoped worker may meet that
narrower claim while still lacking reboot qualification. Neither check authorizes
rebooting a host or interrupting a protected baseline to obtain a receipt.

The [source-wait report](../../scripts/perf/source_wait_report.py) partitions
explicit timing intervals without double-counting overlapping workers or nested
stages. It preserves unknown lock/admission/transfer timings, separates unplaced
durations and worker-seconds from wall time, and rejects conflicting replay IDs.
It never collects data, starts workers or calculates an ETA. Feed the existing
projection tools measured costs only after their clocks and scope are established.

```bash
pytest scripts/perf/tests/test_execution_contract.py scripts/perf/tests/test_dashboard_layout.py \
  scripts/perf/tests/test_video_execution_adapter.py scripts/perf/tests/test_source_wait_report.py
pytest scripts/perf/tests/test_persistent_worker.py
pytest scripts/perf/tests/test_reboot_recovery.py
```

Cases include stopped work posing as running, missing child receipts, stale/incorrect
generations, changed launchers, missing session artifacts, silent downshift versus
evidenced input shortage, pressure warnings versus pressure-only stops, reduced
configured floors despite low busy counts, lost SQL queue rows, and wrong dashboard
order/type/width/position. Extend these cases when implementation reveals a new
failure; do not weaken them merely to obtain a pass.
