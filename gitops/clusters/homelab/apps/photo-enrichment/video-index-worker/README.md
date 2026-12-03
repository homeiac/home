# Piglet index owner

The existing systemd index owner consumes durable accepted-video descriptors on
Piglet. The GitOps Job and recurring installer select immutable, hash-pinned
code; the Mac is not required. A release change gracefully stops this index owner
at its existing publication boundary. Source, extraction and adopter services
are not restarted.

## December 2 indexing cost repair

An isolated copy of the actual queue and the same accepted event measured 28.006
seconds with the old implementation and 17.440 seconds with the correction.
The corrected query JSON exactly equaled a full SQL query of the resulting
database; the normal revision verifier also passed. These are same-event index
processing timings, not a claim of sustained production throughput. Source-access
network time was excluded from that comparison. The initial candidate fixture
omitted its sibling builder module and entered the full-rebuild fallback; that
private test was stopped, preserved, and corrected before qualification.

`performance_patch.py` removes two repeated operations:

- Reuse the already hash-verified prior query result and query only the new delta.
  Merge counts, unknowns and sorted hits without changing the builder or query
  semantics. Unexpected query contracts use the existing full query.
- Reuse the database hash computed in this same attempt when sealing its revision.
  File identity (including ctime) is checked before reuse and before the native
  commit. No persistent hash hints or historical trust bypass is introduced.

Every prior revision is still verified. Source checks, descriptor hashes, final
native compare-and-swap, crash recovery and atomic pointer exposure remain.

`indexer.py` exports exclusive phase durations through the existing node-exporter
textfile directory. The Knowledge Index executive graphs show video backlog,
index backlog, net indexing progress, video acceptances, and measured index phase
seconds per successful entry. Missing/stale measurements are gaps, never zeros.
The phase counter resets on a service restart and Prometheus `rate` handles it.

Run `mise exec python@3.11.15 -- python -m unittest discover -s
gitops/clusters/homelab/apps/photo-enrichment/video-index-worker -p 'test_*.py'`.
Fixtures are pinned native source, not household evidence or credentials.

## PostgreSQL publication

`postgres_indexer.py` consumes the **same native accepted-descriptor outbox** into
`photo_enrichment.household_video_index`. The `partitions`, `observations` and
`frames` views expose confirmed complete partitions. Event IDs fence replay;
source version, descriptor, parent attempt and positive cleanup are revalidated.
There is no new extraction queue and no model work in this migration.

The installer runs a one-time verified SQLite baseline import as a server-owned
systemd operation while the selected old indexer keeps draining. After PG
preflight, only the index service crosses its normal graceful boundary. A failed
migration leaves the original selected service intact. Per-video work hashes only
that video's evidence/delta; it never copies or hashes the shared database.
The old SQLite files remain the last legacy snapshot and are **not** updated by
PG publication. `index-backend.json` explicitly selects PostgreSQL; use the PG
views or the selected runner's `--query-asset UUID` for current search readback.
Queries still require current source authorization; historical evidence is not an
authorization provider or a semantic identity assertion.

Target commit precedes native outbox acknowledgement. An interruption after PG
commit or confirmation replays the same event, validates fresh native ownership,
and acknowledges once. Unconfirmed partitions are hidden. The direct libpq client reuses the already provisioned `/etc/photo-enrichment/pg_service.conf`
and private `pgpass` on Piglet. No passwords are copied or stored in this bundle.
The private runtime wheels are SHA-256 pinned to official PyPI artifacts; package
installation does not modify the extraction or caption Python environments.

Run the tests using the command above. Real PG tests use a disposable Unix-socket
server from `POSTGRES_BIN` (defaults to Homebrew PostgreSQL 16); shared memory must
be permitted. `scripts/photos/postgres-video-index-control.py stage` prepares the
same immutable bundle/import without switching the selected index service.

The baseline import streams frame references directly from the verified SQLite
observations. It does not reread all historical evidence manifests. Legacy samples
with no person observation still exist in their canonical manifests; baseline
`frames_expected` and per-asset `frame_inventory` expose incomplete catalog
coverage explicitly. New video publication imports every sampled-frame reference
from its newly validated manifest. This coverage distinction does not change the
accepted native evidence or discard any retained frame.

The existing bottleneck panel uses durations from the last **successfully committed**
production entry when available. Those gauges change atomically only at completion;
a partial/in-flight attempt cannot replace them. The old five-minute average is a
compatibility fallback until the selected worker emits completed-entry gauges.
PG insert/confirm/source/descriptor phases remain measured; shared-database append
and hash record zero only for a completed PG entry that performed neither operation.
Private one-video trial metrics are excluded from this panel.
