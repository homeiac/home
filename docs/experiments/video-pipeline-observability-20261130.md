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
unavailable. Native policy observations expire after 30 seconds, independently of
the exporter's 90-second UI gate. An unavailable current policy is not replaced by
an expired legacy generation or an invented zero.

A separate, bounded provider overlay prevents racing with the consumer's updates
to `household_progress` in the main reporter config. The overlay cannot replace the
queue, access scope or current consumer generation; invalid overlay data affects
only optional observability.

## Acceptance checklist

- [x] Inspect existing native progress and independent report without actuation.
- [x] Add pinned-report validation and separate missing/invalid availability.
- [x] Test interval/cohort/clock/tamper boundaries and stale-vs-measured-zero.
- [x] Complete scoped source review and deploy the reporter through its owner.
- [x] Validate generated reference layout and all PromQL expressions.
- [x] Merge GitOps presentation, verify actual served values and rendered panels.
- [x] Preserve timestamped aggregate evidence and record final source/served refs.

Source implementation, tests, reporter deployment, dashboard deployment and live
verification remain separate statuses. This slice changes no source allowance,
resources, inference profile, native queue, canonical data or publication gate.

## Deployed acceptance

[PR #328](https://github.com/homeiac/home/pull/328) merged as
`a4a0839bb1f2e67d4eab231cf764b66beebf40a1`. Reviewed source head was
`4428fa5e2c73dea74f1f278146cdc5903232ead8`; runtime source checkpoint was
`c764c01c`. Independent readback matched all five installed runtime files to
reviewed source. The source/consumer owner installed the reporter; this review
changed no worker, allowance, source policy, queue or canonical publication.

The final source suite passed **54 tests and five subtests**; the existing
metrics suite passed **44 checks** and the actual datasource accepted all
**626 PromQL expressions**. Knowledge Index independently repeated the focused
suite and reviewed the optional-provider isolation and freshness boundaries.
GitHub docs build and Claude review passed. Entire did **not** run its agent
because organization credits were exhausted; its failed gate is not a review
pass.

Flux reported Ready on the exact merge revision. Served Grafana **version 97**
matched all **45 video panel definitions**. All **89 datasource queries**
succeeded; 20 returned no series at their sequential observation cutoffs,
including stale observations and unavailable older-helper metadata. These are
not query failures or measured zeros. All 49 exporter-expiry control queries
withheld current values when evaluating existing TSDB data with a later clock.
The actual served layout passed the shared structural checker; all eight
summary/chart panels preserved the original photo reference's geometry and
options, including stat height 4 and chart height 7 in Grafana grid units.

A separate fixed-sample control demonstrated the 30-second native clock fence
for feeder and policy, while the exporter was still fresh. Consumer values were
absent in both local frozen samples, so this local control does not independently
prove that case. Knowledge Index separately demonstrated all three fences at
its earlier fixed sample; that is attributed independent evidence. None of these
clock controls observes future workload behavior. Chrome also visibly showed
fresh feeder and consumer availability at another observation, followed by ten
ready candidates with consumer count absent at a later cutoff. No missing count
is asserted to be zero.

Rendered Chrome checks confirmed the saved overlap panel's 17.5 / 36.4 / 7.76
seconds, the rolling budget's 8 GiB limit, 984 MiB charged, 8 MiB reserved and
7.03 GiB available, and explicit unavailable original/current CPU evidence.
Those sequential values are not a synchronized snapshot. The served whole-count
readback at its own cutoff reconciled **4,483 = 176 saved/reused + 4,284 unfinished
+ 23 failed/withheld**. The serial ETA remains a conditional scenario; this
reporting work does not qualify an overlap speedup or a resource setting.

Private acceptance evidence is retained separately from the unchanged overlap
reconstruction under the dated observability `pipeline-dashboard-v97` archive.
Its eight payload files were rehashed after writing; manifest SHA256 is
`3a15cdf90eeb78a10bebdef1e87dea96cf508728de1b0d46dde343b870cf8044`.
It contains aggregate API, installed-source, rendered-observation and control
receipts, not media, credentials or the private authentication helper. Browser
screenshots were inspected in the review session; no standalone PNG is claimed.

Live panels: [saved overlap](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=panel-331),
[current ready/active](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=panel-333),
[observation availability](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=panel-334),
and [rolling source budget](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=panel-339).
