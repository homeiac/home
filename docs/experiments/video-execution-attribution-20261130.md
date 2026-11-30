# Household video execution attribution

Date: 2026-11-30, America/Los_Angeles. Refs #250.

## Outcome and authority

Attribute each newly accepted household video to its actual execution backend.
The earlier reporter assigned every complete queue row to `mac-cpu`, which ceases
to be valid once remote executors contribute. A scrape host, coordinator process,
model-call count or remote chunk alone cannot establish a completed video.

The producer owns the existing operational queue and its `temporal_execution`
receipts. The reporter adds no DDL, queue writes, second canonical store or model
calls. PostgreSQL/OpenLABEL publication status is unchanged. Queue `complete`
remains a private evidence disposition, not reviewed highlight or canonical credit.

## Binding contract

The producer writes `temporal-execution-origin-v1` after native completion,
before index publication. Its key is `(asset, source_version, stage, profile)`.
The reporter joins the current complete job's source version and accepted manifest
reference to `temporal_stages` and `temporal_execution`, requiring matching joints
stage, profile, reference and digest. The output digest is the **raw manifest-file
SHA256**, matching the native stage checkpoint, not an inner payload digest.

The provenance file is separately raw-byte SHA256 pinned. Its schema, asset,
source version, stage, profile, output reference/digest and execution backend must
match the accepted row; an execution-evidence object must be present. The approved
producer is responsible for establishing that evidence from its pinned run,
resource/runtime and accepted return. A self-authored file is not independently
authenticated execution evidence. Native writer/custody review remains necessary.

Current backend identities are `mac-cpu`, `still-fawn-vm108/cpu`,
`chief-horse-host/cpu`, `fun-bedbug-ct112/cpu` and `pve-vm107/cpu`. The current remote
protocol accepts whole-source outputs on one backend; mixed local/remote outputs
are not supported by this receipt contract. Future mixed execution needs explicit
part provenance and must still count a unique video only once.

Missing legacy proof, source/output mismatch, absent optional schema, tampering,
unknown backend or ambiguous multiple attributions produces `backend="unknown"`.
All complete jobs remain in the total. Compatible reuse is separate. No legacy
Mac migration is inferred from date, current host or a blanket default.
A private disposable validation cache binds each verified execution row to the
proof path/digest and regular-file identity (device, inode, size, modification
and change times). Warm scrapes recheck identity without reopening/hashing old
proofs; new or changed proofs are checked incrementally. The CLI
`--execution-cache` requires a separately provisioned reporter-owned path; it
cannot replace the native queue or its current generation pointer. Cache failure
is optional, and cache bytes establish no execution authority on their own.
Provenance reads are bounded to one MiB per file and 16 MiB per reporting snapshot;
unverified remainder stays unknown rather than blocking queue totals or ETA.

## Metrics and transition

The existing `knowledge_index_video_completed_by_backend` keeps its household
scope, `temporal_evidence` stage and native unit of distinct newly saved videos.
Backend attribution availability is separate. Existing diagnostic/trial scopes
retain their original independent meanings. Local consumer-process observations
remain local; completion provenance never implies current remote occupancy or CPU
advancement. No generator or ConfigMap change is part of this slice.

Historical reattribution is not fresh useful output. The new
`knowledge_index_video_saved_outputs_per_second` measures accepted outputs in a
fixed 900-second window using original `accepted_at`, which must equal the
current native job's `access_observed`. It does not differentiate changing backend
totals. A known native acceptance time contributes even when its executor is unknown;
that output remains in an explicitly unknown-backend component. Invalid/missing
acceptance times withhold the complete window rather than inventing a time.
`knowledge_index_video_saved_output_rate_available` makes that boundary explicit.
The UI must consume this same window in the household and executive charts.
This implementation does not qualify a remote speedup or a new allocation.

## Verification status

- [x] Synthetic reader tests: 92 tests and five subtests (runtime suite; UI checks are separate) across the reporter suite.
- [x] Missing/stale source version, output/profile/digest/executor conflict,
  ambiguous rows, malformed/oversized/tampered proofs and read-budget exhaustion
  preserve unknown attribution and the complete denominator.
- [x] Actual producer `origin`/`record` to reader on disposable SQLite: one remote
  output verified; changing its current source version yielded unknown. The first
  harness attempt failed because it stored an unresolved temporary reference;
  rerun used the native writer's resolved-reference convention. No real media,
  queue or worker was accessed by this check.
- [x] Final existing metrics regression: 44 checks passed; all 664 generated
  PromQL expressions validated against the real datasource.
- [x] Knowledge Index source review found no remaining blocker in deterministic
  traversal, cached validation and accepted-time window mechanics; live costs
  and backend split remain unverified.
- [x] Producer owner reported consumer r8 installed with writer SHA matching the
  exercised source bytes. Independent read-only reporter snapshot subsequently
  validated its first native Mac receipt; whole release deployment is attributed
  to the owner, not independently certified here.
- [x] Owner installed reporter runtime; all six installed Python files and the
  cache CLI flag independently matched source. Live datasource conservation
  passed at the recorded cutoff.
- [x] Merge/serve/render the acceptance-window query follow-up after PR #332.

Producer writer bytes exercised by the disposable integration had SHA256
`2bb2e2555198084fd019fecab81b3c0416f7a2bc63956083814f335894b1afe1`.
That is a source-byte checkpoint, not a claim of a committed or deployed writer.

## First real read-only measurement

At Unix observation time `1796065296.450322`, a cold full reporter snapshot/render
read **333 complete = 1 verified Mac + 332 unknown legacy**. It took 0.313336 seconds
end to end, with one 1,560-byte provenance read. The immediately following warm
snapshot at `1796065296.7598941` retained the same split in 0.286124 seconds,
with zero proof reads/bytes and one cache hit. The attribution helper itself took
0.002641 / 0.018006 seconds. Two adjacent samples do not establish a speedup; they
demonstrate that old proof files are not repeatedly opened on a warm scrape.

Both measurements used a disposable cache and called snapshot/render without
publishing metrics or writing the native queue. The original accepted-window rate
was correctly unavailable because recent legacy completions lacked provenance.
No remote acceptance was present or credited at this cutoff. Historical Mac proof
backfill remains the producer's evidence-bound responsibility.

## First remote acceptance and installed readback

After native r8 accepted the first whole-source remote result, a new read-only
cold/warm pair at `1796065390.1304388` / `1796065390.4082692` read **337 complete =
332 unknown + 4 Mac + 1 PVE VM107**. Cold/warm full snapshot/render took
0.293761 / 0.271427 seconds. Cold validation read five proofs (8,900 bytes); warm
validation read none and reused five verified entries. This is another bounded
observation, not a throughput benchmark or a global optimum claim.

The owner installed reporter checkpoint `8739ed4f` via the existing metrics
LaunchAgent, adding only the private cache argument and preserving the current
native config/overlay. Independent installed-source hashing matched all six
Python files. At datasource observation `1796065455.5196576`, backend totals
were **5 Mac + 1 PVE + 332 unknown = 338 complete**. The native accepted-window
availability was zero and its rate vector absent, as required while recent legacy
work remains unattributed. Compatible reuse remains separate. This independently
confirms remote credit without inferring it from a VM test or a running process.

Final combined local checks after rebasing PR #332: **111 tests and 18 subtests
passed; one existing Grafana frontend-package test was skipped** because its
optional pinned Node dependency was not supplied here. PR #332's actual rendered
frontend acceptance is separately owned by Knowledge Index. Both executive and
household generated reference layouts pass the shared checker. No deployment or
readability pass is inferred from these structural checks.

## Local occupancy refinement

The producer reported that its aggregate `active_workers` can include returned
children awaiting bookkeeping. Both current local-worker projections now count
strict boolean `workers[].alive` observations instead. Missing/invalid worker
observations are unavailable; returned children are excluded. The original
30-second native timestamp fence stays in place even when synchronous adoption
makes the coordinator report late. No PID sampling or inference of remote
occupancy was added. A future independent process observer needs its own current
generation, PID/start-time and zombie-state binding.

## Preserve useful work while executor attribution is incomplete

The first installed checkpoint conservatively withheld a window containing
unattributed recent outputs; its unavailable-rate observations above remain
historical facts. Independent review then required preserving all-executor useful
progress whenever the native completion timestamps support it. The final reader
therefore places such events in an explicit `unknown` executor component instead
of hiding them. The table sums those disjoint components; the chart does not add
an overlapping all-executor total. A regression migrates an output from unknown
to Mac proof and verifies that the original-window aggregate remains exactly one.
Missing/invalid native acceptance times still make the complete rate unavailable.
This refinement does not infer an executor or turn proof migration into new work.

## Deployed acceptance

[PR #333](https://github.com/homeiac/home/pull/333) merged as
`413def4daa71319b09bd81275f3cf4091ff7368c`; final reviewed source was
`0ee68840eecaa02bde5e244d5e2c2aaabf7b4549`. Claude review, documentation build and
workload offline-fitness passed that head. Entire's agent did **not** run because
organization credits were exhausted; its failed gate is not a review pass.
Knowledge Index independently reviewed the final useful-window/alive-flags delta
and passed 54 focused tests. No source/consumer actuation was performed here.

The producer owner installed the final reporter using its existing LaunchAgent.
All six installed runtime Python files independently matched source, including
the cache CLI argument. At a fixed datasource evaluation time
`1796065726.864`, **377 complete = 35 Mac + 3 chief-horse + 2 fun-bedbug + 2 PVE +
3 still-fawn + 332 unknown**. Rate availability was one, and original-window
components included the unknown executor rather than hiding that useful work.
This was a single fixed query cutoff; later queue/visual values can advance.

Flux source and application readback matched the merge revision. Served Grafana
**version 100** matched all **475 generated panel definitions**, including all
45 video panels. All **90 video datasource queries** succeeded; two returned
empty vectors at their observation cutoffs. The actual served executive and
household reference layouts passed the shared checker. The prior PR #332 table
and chart-axis rendering changes were retained.

Chrome rendered household cumulative/backend-rate charts with Mac, all four
remote backends and unknown explicitly separated. Original accepted-time window
labels were visible. The executive ownership table showed **4.00 videos/min**,
execution scope **Mac + provenance-verified remote CPU**, and occupancy **10
Observed local consumer processes** at its own later cutoff. The other components
were not asserted to be current remote occupancy. Browser screenshots were
inspected in-session; no standalone PNG is claimed.

Fifteen aggregate payload/tool files are retained in the private dated
observability `backend-review-0ee68840` archive. Every payload digest was rechecked;
manifest SHA256 is
`3d38de69a17631ba2683558ce895d45f0f73f10a11d1f75d5541d7551a2e6327`.
No raw media or authentication helper is included.

### Subsequent evidence-bound legacy migration

The producer then reported a strictly verified backfill of 184 legacy Mac
receipts, preserving original acceptance times. This changed executor attribution,
not completed output. A separate read-only transaction at `1796065849.875238`
independently read **379 complete = 219 Mac + 4 still-fawn + 4 chief-horse + 2
fun-bedbug + 2 PVE + 148 unknown**. Its 900-second component sum was **54**, exactly
matching a direct native completion-time query in the same transaction; the 184
proof migrations were not counted as new accepted events. The unsupported legacy
remainder stayed unknown. This verifies reporting conservation, not the semantic
quality of those outputs or an independent audit of every migration decision.

The separate two-file backfill readback archive manifest is
`62734c6579a0c99ceed0d5f21824860e95180ea313c3d3ea8bb8bf297a8ad07a`;
the earlier sealed acceptance archive remains unchanged.

Live views: [per-backend useful rates](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=panel-308),
[backend totals](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=panel-309)
and [workload ownership](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?viewPanel=panel-9130).
