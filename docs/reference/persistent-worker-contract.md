# Persistent-worker receipt schema

`check-persistent-worker --contract CONTRACT --observations OBSERVATIONS --at-ns CUTOFF`
is read-only. It checks bound native-observer receipts, not OS truth or permission.
It never disconnects a chat, restarts a service, or supplies a new resource grant.
The native adapter must inventory every actual dependency and verify that declared
storage is persistent on the target host; known temporary paths and resolved
symlinks into them are rejected, but arbitrary remote tmpfs mounts require native
inspection. Receipt copies themselves may be kept in a private test directory.

The contract has `version: 1`, `scope: "production"`, nonempty `service_id`,
`deployment_id`, `queue_id`, and `manager` (`systemd`, `launchd`, or `kubernetes`).
Positive `max_observation_age_ns` and `max_qualification_age_ns` set separate
freshness limits. `artifacts` is a list of unique `kind`, absolute local `path`,
`sha256`, and durable target `deployed_path` entries. Required kinds are `runtime`,
`launcher`, `service_config`, `profile`, and `operating_policy`. `paths` includes
`queue` and `checkpoints`; `dependency_paths` lists all runtime/helper/model paths.
Native adapters must bind the executed configuration, including its policy, to
these hashes; arbitrary declarations do not establish actual enforcement.

The pinned `operating_policy` artifact is JSON:

- `agent_heartbeat_required: false`, `per_batch_agent_approval_required: false`.
- `budget_enforcement: "runtime"`, `authority_enforcement: "runtime"`.
- `restart: "on_failure"` or `"always"`; `reconcile_before_claim: true`.
- Nonempty `budgets` entries: unique nonempty `id`, nonempty `unit`, finite positive
  numeric `limit`, and `scope` of `concurrent`, `cumulative`, or `rolling`. Rolling
  budgets additionally require positive integer `window_ns`. These are the actual
  approved bounds, not universal recommended values.
- `retry`: positive integer `max_attempts`, `max_elapsed_ns`, and `backoff_ns`
  (backoff no greater than elapsed bound); nonempty `retryable` subset of `timeout`,
  `connection_error`, `service_unavailable`; `access_denied`, `source_changed`, and
  `source_deleted` each `"withhold"`; `on_exhaustion: "isolate_source"`.

`observations` contains `current` and `qualification`, each an absolute local `path`
and `sha256` reference. Both records bind the exact `service_id`, `manager`,
`deployment_id`, `queue_id`, and complete `artifact_sha256` kind-to-digest map.

The current record has independently fresh `service_observed_ns` and
`queue_observed_ns`, `loaded: true`, `enabled: true`, `state: "running"`, a native
`instance_id`, and `policy_sha256` matching the pinned operating policy. Current
observations must follow the final qualification event and describe that qualified
native instance. A replacement instance requires a renewed qualification receipt;
the checker does not assume a later restart succeeded.

The qualification record contains a named `management_session_id`, `before`,
`agent_disconnected_ns`, `disconnect_event`, `after_disconnect`,
`restart_requested_ns`, and `after_restart`. A controlled management-probe process
can exercise this behavior; do not terminate a user's actual Codex session or live
service merely to produce a test. Use an authorized isolated qualification slice,
then bind its proven deployed configuration and current native observation. This
check must not become a new production approval loop.
Proof from a separate test service cannot certify a different production service,
deployment, queue or current instance. Keep that deployment's qualification open
until its own matching evidence exists.

Each before/after snapshot records `observed_ns`, native `instance_id`, the same
`management_session_id`, `management_session_present`, unique
`completed_job_ids`, and `checkpoint: {queue_id, id}`. The before snapshot has the
management session present; both after snapshots have it absent.
`disconnect_event` binds the same session ID, its `observed_ns` equals
`agent_disconnected_ns`, and `state` is `"absent"`. All five timeline points are
strictly ordered. The instance survives disconnect unchanged; the restart instance
is different. `after_restart.loaded_checkpoint` equals the exact
`after_disconnect.checkpoint`.

Both after snapshots record interval-specific `executed_job_ids` and `commits`.
Completed IDs must strictly grow, with every new ID in that interval's executed
set and no previously completed ID re-executed. Commits correspond exactly to the
new completed IDs and contain `job_id`, `committed_ns`, `instance_id`, and the
64-character lowercase `output_sha256`. Every commit must follow the disconnect
or restart event, precede its snapshot cutoff, and belong to that snapshot's
native instance. The adapter must independently verify the durable output bytes;
the checker validates these digest claims and time/identity relationships only.

A finite diagnostic may legitimately depend on a controlled session. It must use
the finite execution contract and stay labelled diagnostic: `scope: "diagnostic"`
cannot pass this production check. Missing lifecycle proof is a failed/open
production-independence claim, never a fabricated pass.
