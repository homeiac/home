# Prerecorded SMART goals and result fitness (version 1)

Use this with the playbook's [before-work requirement](../methodology/distributed-ai-performance.md#record-every-agents-smart-goal-before-work).
Keep private goals and native receipts outside Git. The manager captures every
actual assignment before dispatch; use the existing native task inventory rather
than asking the same agent to certify it did not omit itself or its children.

```sh
python3 scripts/perf/workload.py register-goal --goal "$goal" --registry "$registry" > "$registration_reference"
python3 scripts/perf/workload.py check-smart-goals --contract "$contract" --observations "$observations" --at-ns "$cutoff_ns"
python3 scripts/perf/workload.py check-goal-result --registration "$registration_reference" --result "$result_reference" --at-ns "$cutoff_ns"
```

`--registration` and `--result` are JSON files containing path/hash references,
not the referenced records themselves. Preserve the registration output once;
rerunning registration fails rather than overwriting. Preflight raises exit 2 on
missing/inconsistent evidence. Result evaluation prints its classified result and
exits 2 unless status is `attained`; an attained-late result remains visible as
late. These commands do not launch agents, modify queues or stop workers.

The manager must use the preflight as its dispatch gate and result check as its
acceptance gate. The CLI cannot intercept agents launched through an unrelated
tool. Record actual adapter adoption separately; do not call a whole swarm
compliant merely because this repository's offline tests pass. Existing runtime
`workload.py start` sessions are preserved and do not themselves certify SMART
registration. Adding this contract never requires restarting a healthy producer.

APIs:

- `register_goal(goal, registry_dir)` — exclusively writes `<assignment_id>.json` with an internal `time.time_ns()` seal time and fsyncs file/directory. There is no caller-supplied registration-time argument. Returns `{path,sha256,registered_ns}`.
- `check_smart_goals(contract, observations, at_ns)` — exact independent assignment coverage and prework chronology.
- `check_goal_result(registration_ref, result_ref, at_ns)` — frozen target/baseline, executed verification, comparable metrics and guardrails.

These are offline consistency checks. Native adapters must establish roster completeness, first substantive work, timestamp truth, sample populations and output identity. An unsigned local record is not cryptographic attestation. Exclusive API creation cannot prevent a privileged filesystem writer from fabricating records and their purported independent witnesses. Missing evidence fails acceptance; no checker stops a baseline worker. A goal deadline is an evaluation checkpoint, never a runtime lease.

## Evidence references and immutability

A reference is `{path,sha256}`. Named source/test/output inventories add `kind` and must be nonempty with unique kinds. All referenced bytes are rehashed.

Prework source/config inputs and baseline measurements must be retained immutable snapshots, **not editable worktree paths that the implementation is supposed to change**. A result has separately pinned after-version output artifacts. Verification tests are existing frozen scripts/contracts invoked against those outputs. New test code produced by a task belongs in its output snapshot; the preregistered verification method still needs a pinned executable checker or harness.

Registration records are `{version:1,registered_ns,goal}`. The original registry file's native mtime/ctime must not exceed the independently captured registration time; both must precede native first substantive work. This deliberately refuses an imported/copy-created registration file as proof of original chronology. Metadata is supporting evidence, not trusted global time or tamperproof storage. Independent capture before work is still required.

The filename uses assignment_id rather than goal ID, preventing a second goal ID from replacing the same assignment through this API. Existing files, including symlinks, fail exclusive creation. There is no update/overwrite operation. An amended assignment needs a new explicit assignment and prospective goal; it cannot rewrite the old outcome.

## Goal

Required:

- version 1; id and assignment_id use `[A-Za-z0-9_-]+`; nonempty owner, task, specific, relevance; parent_assignment_id is null for root or another declared assignment.
- kind improvement or discovery.
- absolute deadline_ns strictly after registration; deadline_meaning exactly evaluation_only.
- nonempty artifacts with pinned immutable inputs.
- achievability: nonempty rationale plus a pinned evidence reference (prior implementation, measured capacity/method, or another concrete feasibility artifact). Hash consistency does not determine whether that evidence is persuasive; reviewer retains that judgment.
- metric as below.
- comparison_plan: nonempty method, window_policy equal_duration or declared_duration, positive after_duration_ns. Equal duration must equal the baseline measurement window. Declared duration deliberately documents a different planned window; it is not evidence of unchanged workload mix.
- improvement baseline `{state:"measured",evidence:ref}`. Its measurement must predate registration and match input artifact hashes. Target `{direction:"increase"|"decrease",value:finite_nonnegative_number}` must improve on the baseline. Target is an absolute endpoint, not an ambiguous percentage gain.
- discovery baseline `{state:"unknown",reason:nonempty}` and target exactly `{direction:"establish_baseline",value:null}`. A discovery result establishes a measured baseline; it cannot claim numerical gain from invented zero.
- verification: nonempty method and pinned named tests.
- guardrails: nonempty list of unique `{id,metric,direction:"at_most"|"at_least",value}`.

All scalar measurements reject boolean, nonfinite and negative values. The current small schema covers nonnegative measures; negative-valued domains need a separately reviewed extension rather than coercion.

## Metric and native measurements

Metric fields: name, unit, scope, cohort, statistic (all nonempty), kind gauge/ratio/count/rate, output_basis measurement/new_only/all_unique, and sampling `{method,population,minimum_samples}`. Metric object equality freezes all semantics. Gauge/ratio use measurement; count/rate use new_only or all_unique. Ratio additionally requires denominator_definition and integer scale 1 or 100. Rate requires positive rate_period_seconds.

Measurement: exact metric; artifact_sha256 map; value; sample_count >= minimum_samples; integer `0 <= start_ns < end_ns <= observed_ns <= cutoff`. Baseline maps to pinned input artifacts; after/guardrail records map to actual result output artifacts.

Count/rate records include unique new_output_ids and reused_output_ids, disjoint from each other. Expected count is new-only or the unique union as preregistered; rate is that count × rate_period_seconds × 1e9 / (end_ns-start_ns). This rejects replay-inclusive values presented as new work and incorrect denominators. For new_only comparisons, after new IDs may not overlap baseline new/reused IDs. The adapter must distinguish retries, replicas and unique durable outputs correctly.

Ratio records include numeric numerator and positive denominator; value must equal numerator/denominator × scale. Exact metric equality includes denominator and population definitions. Gauge/percentile measurements cannot silently change sampling definitions/minimums. The checker cannot infer real cohort equivalence from dishonest labels; native source binding and independent review remain required.

## Preflight

Contract: version 1, inventory_id, positive max_observation_age_ns.
Observations: assignment_inventory reference and registrations reference list.

The independent native inventory has inventory_id, fresh observed_ns and a nonempty unique assignments list. Each assignment has assignment_id, owner, task, parent_assignment_id, registration_sha256, registration_captured_ns and first_work (null for not-yet-started work, otherwise a reference).

Every declared assignment/agent must have exactly one matching frozen registration. No missing or extra registered assignment is accepted. Parent references must exist in this full roster and the graph must be acyclic. Parent/owner/task identities match the goal. The independently retained registration digest must equal the submitted registration digest. Native original-file metadata and internal registered_ns must be <= registration_captured_ns <= inventory observed_ns.

The parent's captured registration must precede the child's registration. Once a
child has started, the parent must also have a bound first-work event no later than
the child's. This rejects a late parent goal and a supposedly pending manager with
already-started children. It proves ordering of the supplied goal/work records,
not an independently observed delegation instant; native adapters must additionally
establish the playbook's predelegation requirement from actual dispatch events.

A first-work event carries the exact assignment_id/owner/task/parent_assignment_id, input artifact_sha256 and started_ns. Captured seal/native file metadata must be strictly before started_ns, which must be no later than inventory observation. This is the first substantive action, not just the first event an adapter happened to save. Reading instructions needed to register the goal must be honestly distinguished from substantive assigned implementation/experimentation; initial task intake cannot be retroactively claimed preregistered.

Pending assignments can pass preflight with first_work null; that is not evidence they executed. Result qualification requires a non-null first-work observation.

## Result

Result has goal_id, registration_sha256, output_artifacts, before, after, verification, guardrails and prework.

- prework references `{contract,observations,checked_ns}` for a fully revalidated preflight at that recorded cutoff. Its native inventory must contain this exact registration/assignment and non-null first_work. All original referenced records remain hash-bound; a caller-written "passed" flag is insufficient.
- before is the exact frozen baseline reference for improvement; null for discovery. Discovery claimed_gain must be absent/null.
- after references a measurement starting at/after native first work and after registration, with exactly planned duration and metric. Wrong scope/unit/statistic/window/artifacts or missing evidence raises a failure rather than reporting success.
- verification reference has goal_id, registration_sha256, exact output_artifact_sha256 and test_artifact_sha256, executed_ns between after end and cutoff, status passed or failed. Declared tests alone are not executed verification.
- guardrails is exactly one `{id,evidence}` for every frozen guard. Its measurement uses the exact after window and output artifact generation.

Return status: attained, attained_late, missed, guardrail_failed or verification_failed. `target_attained`, `late` and failed_guardrails remain separately visible. Late means any required after observation, verification execution or guardrail observation was available after the frozen deadline. Numerical attainment with a violated guardrail is not success. Missing/incomparable/unexecuted evidence raises a stable `goals:` error. CLI should succeed only for attained; other classifications remain honest output with nonzero acceptance status. No status authorizes stopping ongoing production.
