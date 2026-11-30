# Household video pipeline overlap observability

Date: 2026-11-30, America/Los_Angeles. Refs #250.

## Bounded reporting slice

Consume the independent coordinator-approved overlap report as a hash-pinned,
private retained artifact. Do not execute its sampler, extract media or launch
workers. Append details after existing video panels 301–330 and preserve the
reference six-card/two-chart layout. Explicitly label the existing phase and ETA
calibration as the earlier eight **serial** cycles; do not replace it with a
single short overlap observation.

Read current feeder `ready_sources` and consumer `active_workers`/phase from
existing native progress, with independent observation times and a 30-second
freshness limit, plus the existing 90-second exporter limit in Grafana. Native
ready candidates are current-version source checkpoints requiring access/reuse
revalidation, not a count of SQL pending jobs. Consumer `input_wait` is a
coordinator phase, not a number of waiting workers. A closed feeder's earlier
profile-change stop is not an outage and is not assigned to a successor.

## First saved observation

The report's baseline is 00:13:48.641 PST and cutoff 00:16:12.660 PST. It contains
17.494 seconds of accepted source-transfer union, 36.374 seconds of completed,
non-reused slot-lifetime union and **7.758 seconds of intersection**. These
intervals are nonadditive. Slot launch-to-return lifetime is not pure CPU time.
The original one-second CPU samples were not retained. The approved reconstruction
therefore marks CPU sample counts and the CPU-advancing peak unavailable, not
zero. The earlier mutable analyzer's occupancy sample counter was also insufficient
to prove every interval CPU-positive; no such claim is promoted here.

Four distinct new whole-video adoptions were reconciled. **Three** came from the
concurrent feeder and **one** was already buffered. These are already included
in household totals and cannot be added to coverage again or all credited to
new feeder supply. No throughput gain, optimal allocation or new finish-time
calibration follows from this observation alone.

Approved report SHA256:
`94166c70ecdaae3aa07d055509920bc54e6ff7c2a3a550ac9ba2ab79d308e6b2`.
This is the separately approved `video.overlap.reconstructed.v1` report,
reconstructed from retained native receipts after the temporary original changed
and disappeared. It is not silently substituted under the original hash. The
35-entry private reconstruction manifest is
`5c83bc65acfb20031cf414b99d6867c1ecc35298e6987e8da71b292b00977e52`.
Only bounded aggregate fields become metrics. Native identities, original media,
raw model answers and private paths stay out of metric labels and Git.

## Standing-policy and legacy constraint separation

The legacy loader previously compared cumulative charges/reservations with its
first-activation cap, and an invalid constraint could abort queue and ETA export.
Lifetime accounting can legitimately grow beyond that historical cap. The fixed
loader preserves it as a reference, rejects malformed optional data independently,
and continues authoritative counts/serial projections. Tests cover both over-cap
lifetime growth and malformed/missing/horizon-mismatched/nonfinite legacy inputs.

Current policy comes from the native standing-source read-only budget API, using
the exact admission arithmetic rather than a second calculator. The reporter
follows the installed source LaunchAgent's immutable code release and either its
release-local config or owner-controlled `native-control` pointer. Runtime roots
and policy digest are validated; config/plist changes during collection withhold
that optional sample. Only `standing_source --budget-status` executes, bounded to
three seconds with bytecode writes disabled. It never invokes the supervisor.

Activation, trailing-window charged/reserved/available, owner-gated effective
allowance and lifetime charges are distinct. Configured normal/pressure ceilings
are not selected instantaneous speed; selected speed remains unavailable without
on-host evidence. Additive metadata missing from an older qualified helper stays
unavailable. Native policy observations expire after30 seconds, independently of
the exporter's90-second UI gate. An unavailable current policy is not replaced by
an expired legacy generation or an invented zero.

A separate, bounded provider overlay prevents racing with the consumer's updates
to `household_progress` in the main reporter config. The overlay cannot replace the
queue, access scope or current consumer generation; invalid overlay data affects
only optional observability.

## Acceptance checklist

- [x] Inspect existing native progress and independent report without actuation.
- [x] Add pinned-report validation and separate missing/invalid availability.
- [x] Test interval/cohort/clock/tamper boundaries and stale-vs-measured-zero.
- [ ] Complete scoped source review and deploy the reporter through its owner.
- [ ] Validate generated reference layout and all PromQL expressions.
- [ ] Merge GitOps presentation, verify actual served values and rendered panels.
- [ ] Preserve timestamped aggregate evidence and record final source/served refs.

Source implementation, tests, reporter deployment, dashboard deployment and live
verification remain separate statuses. This slice changes no source allowance,
resources, inference profile, native queue, canonical data or publication gate.
