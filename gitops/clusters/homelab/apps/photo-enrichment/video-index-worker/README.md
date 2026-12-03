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
