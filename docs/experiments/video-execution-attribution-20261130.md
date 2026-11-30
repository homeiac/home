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
totals. An unknown recent output or unknown acceptance time withholds this rate;
unknown historical outputs outside the window retain their unknown totals.
`knowledge_index_video_saved_output_rate_available` makes that boundary explicit.
The UI must consume this same window in the household and executive charts.
This implementation does not qualify a remote speedup or a new allocation.

## Verification status

- [x] Synthetic reader tests: 92 tests and five subtests across the reporter suite.
- [x] Missing/stale source version, output/profile/digest/executor conflict,
  ambiguous rows, malformed/oversized/tampered proofs and read-budget exhaustion
  preserve unknown attribution and the complete denominator.
- [x] Actual producer `origin`/`record` to reader on disposable SQLite: one remote
  output verified; changing its current source version yielded unknown. The first
  harness attempt failed because it stored an unresolved temporary reference;
  rerun used the native writer's resolved-reference convention. No real media,
  queue or worker was accessed by this check.
- [x] Existing metrics regression: 44 checks passed before the cache/rate refinement; final rerun pending.
- [x] Knowledge Index source review found no remaining blocker in deterministic
  traversal, cached validation and accepted-time window mechanics; live costs
  and backend split remain unverified.
- [ ] Pin producer writer revision and deployment through its owner.
- [ ] Install reporter through its owner; independently verify native-to-served
  backend counts, unavailable states and total conservation.

Producer writer bytes exercised by the disposable integration had SHA256
`2bb2e2555198084fd019fecab81b3c0416f7a2bc63956083814f335894b1afe1`.
That is a source-byte checkpoint, not a claim of a committed or deployed writer.
