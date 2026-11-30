## Reboot recovery evidence

`workload.py check-reboot-recovery --contract CONTRACT --observations OBSERVATIONS
--at-ns CUTOFF` is a separate read-only boot check. Passing the process-restart or
agent-disconnect check does not prove boot recovery. This command never reboots a
host, changes a service, authorizes new work, or extends a resource policy.

Keep native proof and fixture results separate. Do not reboot or stop protected
production merely to collect qualification. Use an already authorized boot event or
an expressly approved isolated test. An isolated host's proof cannot certify a
production host with a different identity or deployment. Until native proof exists,
report production boot recovery as unverified; deterministic test success is not
live boot acceptance.

The contract contains:

- `version: 1`, `scope: "production"`, stable nonempty `host_id`, `service_id`,
  `deployment_id`, `queue_id`, and `manager` (`systemd`, `launchd`, `kubernetes`).
- Positive integer `max_observation_age_ns` and `max_qualification_age_ns`.
- `artifacts`: unique `kind`, absolute evidence-copy `path`, `sha256`, and persistent
  target `deployed_path`. Required kinds: runtime, launcher, service_config,
  profile, operating_policy. All interpreted records bind the complete digest map.
- `paths` with queue and checkpoints, plus all actual `dependency_paths`. Known
  temporary paths and symlink targets are rejected. Native adapters must additionally
  establish persistent mounts on the execution host; local path syntax alone cannot.

The pinned operating policy contains `agent_heartbeat_required: false`,
`per_batch_agent_approval_required: false`, runtime authority and budget enforcement,
and nonempty typed budgets. Each budget has unique `id`, nonempty `unit`, positive
finite `limit`, and scope concurrent/cumulative/rolling. A rolling entry additionally
requires positive `window_ns`, nonnegative integer `window_origin_ns`, and
`window_semantics: "fixed_aligned"`. This checker currently qualifies aligned fixed
accounting windows, not sliding-window ledgers. Do not relabel a native sliding limit
as fixed to pass; extend the adapter/check with that ledger's actual expiry proof.

Policy `boot_recovery` contains:

- `trigger: "system_boot"`, `enabled: true`, `interactive_login_required: false`.
- `manager_domain: "system"` for systemd/launchd or `"cluster"` for Kubernetes.
  A macOS GUI LaunchAgent alone fails; it depends on user login.
- `reconcile_before_claim: true`.
- `readiness` entries for exactly storage, network, access; each has positive integer
  max_attempts, max_elapsed_ns, backoff_ns (backoff within elapsed bound) and
  `on_exhaustion: "defer_without_claim"`.
- access_denied, source_changed and source_deleted all `"withhold"`; readiness must
  never turn a denied or changed source into permission to process it.

Observations reference `current` and `qualification` by absolute local path/SHA256.
Both bind host_id, service_id, manager, deployment_id, queue_id and artifact_sha256.

Current state contains independently fresh host_observed_ns, service_observed_ns,
queue_observed_ns, loaded/enabled true, state running, the native manager_domain,
boot_id, instance_id, and policy_sha256. It must describe the exact post-boot host
boot and service instance qualified by the proof and be observed after that proof.

Qualification contains `before`, `boot_event`, `after_boot`:

- Before records observed_ns, native boot_id/instance_id, completed_job_ids,
  checkpoint `{queue_id,id}` and budget_counters.
- Boot event records stable host_id, previous_boot_id, a different native boot_id,
  and started_ns. A process restart within one boot fails this check.
- After boot records boot_id, new instance_id, service_started_ns, ready_ns,
  first_claim_ns, observed_ns, interactive_login_present false and
  management_session_present false. All timeline points are strictly ordered.
- startup_event binds trigger system_boot, manager_domain, host_id, boot_id,
  instance_id and started_ns exactly to the declared native startup observation.
- session_observation covers from_ns=boot started through_ns=after observed, with
  empty interactive_login_events and management_session_events. Native observers
  must actually cover the interval; a final absent process alone does not prove it.
- readiness has storage/network/access entries, each state ready, new boot_id, and
  observed_ns between service start and ready_ns. No first claim precedes readiness.
- loaded_checkpoint equals the before checkpoint. reconciliation binds host_id,
  boot_id, instance_id, queue_id, the same checkpoint, claim_state recovered,
  observed_ns after service start but before first claim, and restored budget_counters.
- completed_job_ids must strictly grow. Interval-specific executed_job_ids cannot
  include previously completed jobs; every new completion must be executed in this
  instance. Commits exactly cover the new IDs and bind job_id, committed_ns after
  first claim and before the after cutoff, native instance_id and output_sha256.
  Native adapters must independently verify the committed bytes.

Budget counters are per budget ID; sums cannot hide a reset. Before, reconciliation,
after, and current records include exactly every cumulative/rolling ID. Values have
matching unit, nonnegative finite used no greater than the pinned limit, and stable
nonempty epoch_id. Cumulative usage cannot decrease across any transition, including
restoration before first claim. Rolling values additionally have window_id,
window_start_ns, window_end_ns aligned with the pinned origin/duration and containing
the observation cutoff. Usage cannot decrease in the same window; a changed window
requires forward expiry and a different ID. Epoch changes do not erase usage.
Concurrent limits remain pinned runtime policy rather than cumulative counters.

A pass certifies consistency of these hash-bound observations only. It is not proof
that arbitrary agent-authored statements describe actual OS state, that a budget is
authorized, or that derived evidence is semantically correct. Missing native boot
proof must remain explicit and fail this acceptance claim.
