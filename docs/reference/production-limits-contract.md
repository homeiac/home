# Effective production-limit evidence

`workload.py check-production-limits --contract CONTRACT --observations OBSERVATIONS
--at-ns CUTOFF` is read-only. Failure rejects a claim that the current limits are
supported. It does not stop workers, remove a control, approve higher load, or require
fresh human permission for every limit. Use retained applicable evidence first.
A new live higher-load trial is not required merely to satisfy this checker.

The contract has version 1, scope production; nonempty workload_id, host_id,
service_id, deployment_id, policy_id, profile_id; positive max_observation_age_ns
and max_evidence_age_ns. Required artifact kinds are runner, config, profile, policy.
Each has an absolute local path and SHA256. Additional pinned config and nested
runner artifacts may be included. A runner kind is `runner` or ends in `_runner`.

`operating_policy` is exactly mode standing, agent_renewal_required false, and
pilot_hard_end_ns null. Without selectors for all three flags, those fields must
exist with identical typed values in the pinned policy JSON (extra native fields
are allowed). `policy_selectors` may map each semantic flag to artifact_kind and
JSON pointer into exact native JSON when field names differ. Every supplied selector
is checked. Any semantic flag present in the native policy must agree even when
selectors are complete; selectors cannot hide conflicting pinned policy values. Missing native evidence remains a gap: do not manufacture normalized
configuration or stop valid production to obtain a pass.

`limits` is a list with unique IDs. An honest empty list is valid only when the
native adapter also reports an empty effective-limit dictionary. Do not invent a cap
to pass this check; inventory completeness remains an independently reviewed adapter
claim. Each entry contains:

- id; unit; finite nonnegative numeric value (booleans are rejected).
- control_kind: workers, batch_size, transfer_rate, input_bound, resource_budget,
  or per_job_deadline. An administrative lease expiry is not a production control.
- applies_to: exact component/context; runner_kind: its pinned runner artifact.
- capacity_scope: total, incremental, or per_job. These meanings are not interchangeable.
- selector: `{artifact_kind,pointer}` selecting the actual scalar value from a
  pinned JSON file. This supports ordinary config fields such as `/workers` and
  separate source-policy files, without inventing a `limits` dictionary in production.
- evidence: absolute path/SHA256 reference to the typed justification record.

Observations contain `current`, a path/SHA256 reference. Current binds all six identity
fields and the complete artifact_sha256 map, has independently derived observed_ns,
and includes effective operating_policy and `limits`: a dictionary from limit ID to
exactly unit/value/control_kind/applies_to/runner_kind/capacity_scope. Current IDs
must equal the contract IDs; effective values must equal both native selected
configuration and declared values. A silent lower CLI/environment/subprocess cap,
extra discovered control, or changed selected runner fails. The native adapter
must enumerate all actual overrides and hardcoded/subprocess defaults. JSON pointer
checks cannot prove that an adapter discovered a hidden control; document inventory
coverage and unresolved gaps explicitly.

Every evidence record binds all six identity fields, artifact_sha256, limit_id,
all six control descriptor fields, kind, observed_ns, valid_from_ns and nullable
valid_until_ns. Explicit expiry is honored. A fresh current configuration does not
freshen old dynamic measurements. Evidence validity here is acceptance/review
validity, not a new runtime shutdown timer or periodic chat-renewal requirement.
`source` references the detailed evidence by absolute path/SHA256. Source binds
workload_id, host_id, limit_id, unit and observed_ns no later than the wrapper.
Measured/protected/correctness sources also bind exact target runner/profile hashes.

Supported kinds:

**measured_contention** — Numeric capacity, reserved, cost_per_unit; matching
resource_unit/cost_resource_unit and cost_control_unit; constraint measured_capacity;
reservation_basis configured_floor. Capacity and cost have independent fresh
observation timestamps; every reservation has its own timestamp. Derivation is
floor_headroom or headroom_ratio, exactly `(capacity - reserved) / cost_per_unit`
with optional floor. No arbitrary smaller value qualifies. Pinned reservation_contract
has host/resource unit, validity interval and explicit peer IDs/configured workers,
duty_percent and minimum_amount. Actual reservations must cover exactly those peers,
preserve worker/duty/amount floors, and sum exactly to reserved. Current
supporting_contract_sha256[limit_id] must equal that active contract digest.

This formula normally yields incremental capacity. For a total worker bound,
source additionally names own_reservation_id and baseline_units. The corresponding
actual and contracted reservation must name this workload, both worker counts must
equal baseline_units, and its reserved amount must cover baseline_units times unit
cost. Total equals that protected baseline plus derived headroom. Another workload's
baseline cannot inflate the total; free headroom cannot silently replace the baseline.
Per-job bounds cannot use this headroom derivation.

**protected_service** — Pinned peer_contract contains peer_id, metric, metric_unit,
maximum, aggregation max, current validity, configured worker/duty floor,
min_samples (at least two), and max_sample_gap_ns. Current supporting_contract_sha256
must match. Source has matched baseline, selected and higher phases with settings,
cohort_sha256, start/end, worker/duty counts, and timestamped numeric samples. JSON
key order is irrelevant; baseline precedes nonoverlapping trial phases. Higher may
precede selected. Equal windows and peer allocations, complete bounded-gap coverage,
fresh component clocks and unchanged cohort are required. Selected setting equals
the cap; baseline/selected satisfy the existing peer budget and the higher setting
violates it. This supports a measured bound, not global optimality or permission to
run another higher setting. A single healthy current sample cannot justify a cap.

**correctness** — Pinned test_source and fixture, invariant_id, exact runner/profile.
at_bound setting equals the cap with integer exit_code 0; above_bound has a higher
setting, nonzero integer exit_code and invariant_error. Both reference parsed result
records containing observed_ns, invariant_id, setting, unit, outcome holds/violated,
runner_sha256, profile_sha256, test_source_sha256 and fixture_sha256. Unrelated failed
logs or an agent's pass boolean cannot qualify. An unchanged applicable invariant
proof does not expire solely because a generic measurement-age interval elapsed.

**explicit_user** — Native user-source receipt has speaker user, message_id, nonempty
text, exact numeric value, directive maximum, control_kind/applies_to/capacity_scope,
and explicit effective interval (nullable end for standing instructions). Current
user_directives[limit_id] names that still-applicable message. A starting target such
as “start at ten” does not establish a permanent maximum of ten. Native authenticity,
interpretation and supersession require independent review; arbitrary speaker/text
strings are not user authorization. Old but still-valid standing instructions do not
require repeated approval to pass.

**hardware** — Source has stable physical_id, native_property, bound_type
native_hard_maximum, property_unit, applicable control kind/context/capacity scope,
and reported_capacity exactly equal to the cap. Current hardware[limit_id] records
matching physical_id/native_property/reported_capacity/property_unit and a fresh
native observed_ns. A static property may remain applicable while current device
identity is revalidated. Logical CPU count or low utilization is not automatically
a hard maximum on worker count.

Only measured-contention and protected-service evidence uses max_evidence_age_ns
for measurements and component clocks. Static proof is checked for time ordering,
identity/configuration applicability and explicit expiry, not arbitrary reapproval.
Current observations are always fresh. A pass checks bound consistency only—not
measurement truth, completeness of arbitrary source code inventory, permission to
change production, or suitability of an unmeasured configuration.
