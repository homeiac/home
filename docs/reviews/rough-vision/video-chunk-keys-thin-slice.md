# Video and chunk database keys: finite verification

The [target ER and C4 design](../../architecture/video-enrichment-target.md) was
pushed in PR447 before the migration. This note records the bounded implementation;
the diagrams remain target-design views.

## What changed

New enrichment uses the existing video ID and result tables. Additive key tables
link each result to its video version, chunk, input context, and predecessor
results. Legacy callers and saved JSON remain intact. A database constraint
prevents a new `linked_*` result from committing without ownership. Composite
foreign keys reject a chunk or context from a different video/version.

The server prepares links once and commits one transaction. It retains one
database connection across an authenticated worker session. Psycopg's
[pipeline mode](https://www.psycopg.org/psycopg3/docs/advanced/pipeline.html)
batches the statements inside that transaction; it does not weaken ACID.
Normal publication has no duplicate save, result recomputation, media rehash, or
post-commit verification query. A separate `--verify` option performs thin-slice
readback. Normal result and metrics reads use PostgreSQL, preserving review masks.

Retries retain the operation ID. A missing lookup can mean another transaction
is still committing; retrying that same key waits and checks the full request
digest. An uncertain or mismatched transport response invalidates that session,
so a late reply cannot answer a different request.

## Observed checks

- Real PostgreSQL tests in disposable schemas passed 19 cases, including wrong
  video/chunk/context/dependency links, incomplete writes, missing ownership,
  same-ID conflicts, an uncommitted competing writer, and the first specialist
  link racing with a parent-owner update.
- The unchanged installed native index writer matched the exercised source hash.
  Its real private-PostgreSQL replay passed with an enrichment-linked frame.
- Four existing examples were normalized and queried: four video summaries and
  52 baseline chunks, represented by 112 generic and decision/specialist rows.
  Thirty-six performance chunks are single-sample points, not duration events.
- The original generic and specialist data remain additive. Queries preserve
  36 native face candidates and nine reviewed appearance-confidence masks. They
  do not turn candidate face links or supplied guide context into named identity.
- The actual Daft entry point completed a further one-source composition test
  using saved results and the new publisher. This is an additional trial of an
  existing video, not a fifth unique video or another model inference.
- Protected index, action and rough-coordinator PIDs and restart counts matched
  before and after migration. The separate read-only metrics timer was updated.

The first live write encountered a measured PostgreSQL WAL-write wait; a later
request lost its client acknowledgement but committed. Recovery used the same
operation ID. In the subsequent session, the two **new** example writes took
0.435 and 0.457 seconds end to end, including preparation. Their reads took
0.101 and 0.174 seconds. The first two examples in that session were recoveries,
not new writes. These are observations, not a controlled throughput benchmark or
a claim that one code change explains all timing differences.

## Evidence and remaining bounds

Private evidence is retained under `.local/db-key-fix/` in the implementation
worktree: schema-before/after, qualification-001 through qualification-004,
linked-001/002, the final immutable server release, and daft-default-001 with its
executed source copies. The initial specialist-owner guard was strengthened
after migration to close a concurrent first-reference/update race; both the
original and corrective receipts are retained.

Actual SDK spans distinguish preparation and database transaction/commit.
Collector delivery acknowledged 23 spans with no pending packets in that check.
The attempted served Tempo readback failed because its service had no endpoints;
a read-only inspection found its hosting node NotReady. No cluster restart or
capacity change was made for this database repair. Export acknowledgement is not
claimed as served or rendered trace verification at that time.

After Tempo returned, fresh reads verified all four exact saved-result traces
and the actual Daft trace `343925d7db91358bf1888c7afdadb586`. The latter has
12 unique spans with all parents present. The owner followed the dashboard link
to Grafana Explore and visually checked the expanded waterfall, including the
database transaction: 138.27 ms within the 1.53-second saved-result test. These
are retained execution timings, not new model calls or a throughput benchmark.
The recovery receipt is `.local/tempo-recovery/restored-001/verification.json`,
SHA256 `fc64278f9864773f650af048f1b08e8c2bbd5f204aa11544d24624e95153f41b`.
No infrastructure restart or enrichment replay was required for that verification.

Focused tests passed. The unrelated `proxmox/homelab` suite could not start because
`poetry` was unavailable in this environment. General scaling, durable general
intake/restart qualification, and calibrated semantic accuracy remain outside
this finite result. No model, pose, face or transcription calls were added.
