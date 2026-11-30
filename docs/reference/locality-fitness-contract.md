# Locality fitness contract (version 1)

API: `check_locality_fitness(contract, at_ns)`. CLI: `workload.py check-locality-fitness --contract FILE --at-ns INTEGER`.

This reads digest-bound local artifacts and returns `scope: static_design_consistency_only` with checked stages and separately declared/verified test IDs. It runs no tests, benchmarks, network calls, or production actions. A pass does not prove the architecture model is complete or that receipts are authentic runtime observations. Native adapters/reviewers must establish the actual path and the completeness of access edges, including nested subprocess/model/index transfers. Missing evidence is an acceptance gap, not a request to stop working production.

Every file reference is `{path, sha256}`. `contract` has `version:1`, nonempty `workload_id`, `artifacts:[{kind,path,sha256}]` with unique kinds including `source` and `config`, and a `model` file reference. Extra pinned artifacts may include profiles, wrappers and native configuration. The model and each evidence/verification record contain the exact `workload_id` and full `artifact_sha256:{kind:digest}` map.

## Model

`fitness_tests` is nonempty, with unique `{id,level,status,artifact}`. Level is static / compile_type / focused_tests / runtime. Status is declared or verified. Verified tests add a `receipt` reference containing binding, `test_id`, `level`, `test_sha256`, `result:"passed"`, and integer `0 <= started_ns <= ended_ns <= observed_ns <= at_ns`. Merely hashing a test does not mean it ran.

`validation_hierarchy` is exactly the ordered list static → compile_type → focused_tests → runtime, each with `level,status`. Status is declared, verified, or not_applicable. Only compile_type permits not_applicable, with a nonempty reason. Verified levels require nonempty `test_ids` referencing verified tests of that level; every earlier applicable level must already be verified, and the earliest execution start cannot precede the previous level's latest execution end. All levels declared is valid for static design consistency; no live work or compilation is required just to pass.

`placement` has `selected`, `reason`, and exactly two `alternatives`: strategies compute_near_data and reusable_data_near_compute. Each has integer nonnegative `transfer_bytes`, `requests`, positive `expected_reuse_count`, and nonempty `applicability`. Costs describe the same documented planning scenario; the checker cannot prove that prose's equivalence or choose the architecture. Busy source hosts can justify bounded reusable replicas rather than compute colocation.

`stages` is nonempty with unique `id`, nonempty `fitness_test_ids` referencing declared tests, nonempty `access_edges`, `repeated_work`, and `barrier`.

Each access edge has:
- unique-within-stage `id`; `tier` cpu_cache/ram/disk/network; `cache_state` cold/warm/mixed/unknown; `cache_layer` cpu/page/device/application/none/unknown.
- nonnegative integer `working_set_bytes`, `payload_bytes`, `request_count`. Payload is **total bytes crossing this edge**, not working-set or decoded bytes. Counts are descriptive: the checker does not multiply percentiles by request counts or claim an additive end-to-end time.
- `transfer_mode` local/one_time_staging/per_job; positive integer `expected_reuse_count`; `identity` with exactly nonempty source_version/profile/operation_version.
- one_time_staging requires nonempty `cache_affinity` and integer `max_retained_bytes >= payload_bytes`.
- per_job with expected_reuse_count >1 requires nonempty `invalidation_reason` and a pinned `invariant` source/test reference. Repeated identical full-source/model/index transfer cannot be silently represented as a free local access.
- `latency` and `bandwidth` metrics as below.

## Metrics and arithmetic

Each metric has `kind` measured/estimated/unknown; `unit`; `value`; `statistic` mean/p50/p95/p99/maximum/nominal/unknown; `boundary` operation/file_read/device_io/link/transfer; exact matching tier/cache_state/cache_layer; nonempty `applicability`.

Latency units: ns/us/ms/s. Bandwidth units: bit/s, Mbit/s, Gbit/s (decimal bits), B/s, MiB/s, GiB/s (binary bytes). Non-unknown values must be finite nonnegative numbers excluding booleans; bandwidth must be positive. Unknown requires null value and nonempty reason. Known metrics require an evidence file with binding, edge_id, observed_ns and `metric` exactly matching all metric fields except evidence. This prevents relabeling p95 as mean, estimated as measured, or page-cache as device observations without changing the cited evidence. Warm page-cache measurements cannot assert device_io boundaries; actual device-controller cache observations remain distinguishable. Static source timestamps need not be periodically refreshed; applicability to current pinned artifacts must remain explicit.

Optional network `serialization` requires link-bound known nominal/maximum bandwidth and `kind:"assumed_rate_serialization_lower_bound"`, nonempty `assumption`, `seconds` equal to payload_bytes / converted bytes-per-second (relative tolerance 1e-9, absolute 1e-12). It is conditional on the specified rate, not a universal physical bound or measured payload latency.

Optional `observed_seconds` must be finite and at least the conditional bound, with exact integer `wire_bytes == payload_bytes` and `compression:"none"`. It requires an evidence reference with binding, edge_id, observed_ns and `serialization` exactly equal to the asserted object excluding evidence. Compressed/mismatched payload comparisons must be modeled separately; this narrow comparison refuses them.

## Reuse and barriers

`repeated_work.occurs` is boolean. If true, operation is fetch/decode/full_rebuild; identity has exactly source_version/profile/operation_version. Strategy reuse needs positive integer max_retained_bytes/max_entries and nonempty invalidation rule. Strategy invalidate needs nonempty reason and pinned invariant reference. A changed profile/source must be represented explicitly; opaque cache labels do not establish compatibility.

`barrier` has boolean wait_all and independent_ready_work. When both are true, require nonempty correctness_dependency and pinned invariant reference. Independent ready work is not forced behind an unexplained whole-batch barrier. These are authored source-bound design obligations with regressions, not execution-derived proof.
