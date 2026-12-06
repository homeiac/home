# Video summary Kubernetes qualification

## Deployment record

As of 2026-12-06, PR #500 is merged at
`2ae65e5e6fae68651a215eb8725b2aac11ea652a` and Flux has deployed the reader in
namespace `video-summary`. It reuses PR #499's Poetry project (`861861d2`).
Piglet's socket and default clients remain active. There is no cutover, worker
change or old-service retirement.

- Running and registry-verified image:
  `ghcr.io/homeiac/video-summary-service@sha256:83fddcba960b6ca020fcf0555f8904385dc6d24372d21864fa6015e08ba63ad3`.
  Image source: `61241495be3c0ef777da989b8be25e575dee0382`.
- Deployment observed ready 1/1, no restarts. Dedicated database reader audit
  passed: no mutation grants, ownership, privileged attributes or inherited roles.
  No Kubernetes token is mounted. The tested Ollama port is blocked by egress.
- All six complete live responses match Piglet exactly. All six filename, UUID
  and Immich-link variants agree. Unauthenticated data requests return 401.
- Completed frame-photo catalog matches Piglet exactly: 1,338 entries.
- Receipt bridge contains 4,137 fresh preparations (1,051,439,126 bytes). Its
  first-copy timeout was fixed by bounded pipelining; a subsequent scheduled
  refresh succeeded with zero copies, zero missing files and 1,338 frame photos.
- Both current HTTP video catalogs time out at their 20-second query limit.
  The unchanged query returned all 4,017 rows in 6.866 seconds with transaction-local
  nested-loop/JIT settings disabled. That scoped fix is prepared for the next image;
  it is not yet deployed or verified through the HTTP catalog route.
- Independent authority acceptance did not complete: its first run failed on lookup
  case 2 and its isolated repeat reached catalog case 3 before a route failure.
  These are harness/read failures, not reported evidence mismatches.
  Do not claim full live qualification until this harness passes.
- VPA `homelab-fleet` is recommendation-only; observed recommendation 203m CPU and
  250Mi memory. Current request remains 100m/128Mi, memory limit 512Mi.

The Immich-backed search and query registry are prepared separately from the
running lookup image. Seventeen local transport/validation tests pass. Four live
synthetic Bonsai translations cover exact metadata, visual best effort, unsupported
pose counts and partial metadata matches. The native Immich adapter has **not**
been live-qualified. Dedicated `asset.read` key creation and runtime Secret update
were rejected by automatic approval review pending explicit user authorization;
no such key was created by the rejected action. The additive search endpoints return `search_not_configured` until the dedicated
key is present. This permits the original catalog repair to roll out independently;
it does not qualify native search or authorize credential creation.

## Address and callers

The deployed stable HTTPS address is
`https://video-summary.app.home.panderosystems.com`. Flux uses the existing
Traefik gateway, wildcard DNS and wildcard certificate. The route accepts only
private LAN/Tailscale sources and requires a bearer token for all data endpoints.
The token is supplied out of band, never in Git or chat output.

An authorized operator can save the consumer token to a new private file using
`scripts/photos/video-summary-service/get_consumer_token.py --output PRIVATE_FILE`.
Other authorized chats can then set `VIDEO_SUMMARY_URL` to the HTTPS address and
`VIDEO_SUMMARY_TOKEN_FILE` to that file when running
`scripts/photos/rough-vision/video-summary`. The existing CLI supports exact
filenames, asset UUIDs, Immich links, `list`, and `photos`. Omit those environment
variables to keep using Piglet.

The API pod has no Kubernetes token, RBAC grant, SSH key or host mount. It runs
non-root with a read-only filesystem, dropped capabilities and the default
seccomp profile. The currently deployed policy permits only its two database connections and DNS.
The prepared search policy adds only Bonsai and the native Immich HTTP service.
The consumer token and database passfiles are copied to a memory-only volume
with mode 0600; registry access uses the existing pull identity in a separate
operator-owned Secret.

## Evidence semantics

Both deployments reuse the same reader and response contract. Current Immich
metadata is read from its database with SELECT-only access to the eight queried
tables. Preparation packets are copied verbatim by a separate Piglet timer and
rechecked against their registered SHA-256 and source identity by the API.
The photo catalog is copied from the exact campaign selected by the existing
backfill health configuration. This exporter reads files and receipts; it does
not invoke inference, enqueue work or change workers.

The bridge expires evidence after 15 minutes without a successful source check.
Preparation absence is represented as `saved_packet_unavailable`; stale or absent
photo receipts return HTTP 503. Source mismatch remains
`saved_packet_binding_mismatch`. The bridge therefore has bounded freshness and
retains a dependency on Piglet and the backfill receipt pod. It is not a migration
of those authoritative files.

The known upstream Wikimedia context omission is separate from this deployment.
Lookup-time context must still return the existing cache entry. The acceptance
harness reports lookup correctness and upstream indexing misses independently.

## Rollout, verification and extension

Follow the operator phases in the
[project README](../../scripts/photos/video-summary-service/README.md#kubernetes-reader-parallel-qualification).
All workload changes go through Git and Flux. Only runtime credentials are
operator-provisioned outside Git. No direct `kubectl apply` rollout is used.

Run `verify_k8s.py --cases PRIVATE_CASE_FILE --token-file PRIVATE_TOKEN_FILE`.
It compares the six complete responses with Piglet, checks filename/UUID/link
agreement, compares completed video/backfill/frame-photo catalogs, and invokes
`scripts/photos/rough-vision/accept-video-summary.py` against the same API.
Private cases and full responses stay out of logs and Git.

Use `check_reader_grants.py` to check that the reader roles have no data mutation
permissions, object ownership, privileged attributes or inherited roles. Use
`check_exporter.py` to inspect freshness-export state without printing receipts.
After rollout verify the actual image ID, Flux applied revision, VPA and network
policy, then record the live results here before claiming qualification.

Extend reader joins in `video_summary_service/reader.py`, Immich joins in
`immich.py`, and only transport/auth in `api.py`. Keep `/v1` additive. Extend
explicit database grants and the independent acceptance checks for each new
source. Rebuild and verify the immutable image before updating the two image
references in the Deployment. Roll back through Git/Flux; keep the old socket
service and default clients intact throughout.
