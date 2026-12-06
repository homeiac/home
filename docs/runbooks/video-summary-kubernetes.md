# Video summary Kubernetes qualification

## Deployment record

As of 2026-12-06, PR #501 is merged at
`c6c63c942f447b948ec4ccfa0165bbc6dee615f2` and Flux has deployed the reader in
namespace `video-summary`. It reuses PR #499's Poetry project (`861861d2`).
Piglet's socket and default clients remain active. There is no cutover, worker
change or old-service retirement.

- Running and registry-verified image:
  `ghcr.io/homeiac/video-summary-service@sha256:354666b990a3010032a725bf6d388cbbb892294d75010a0877e771fef8461ffa`.
  Image source: `5cfa6a27ab1572a5dc67f4333a4061d6e1f00c02`.
- Deployment observed ready 1/1, no restarts. Dedicated database reader audit
  passed: no mutation grants, ownership, privileged attributes or inherited roles.
  No Kubernetes token is mounted. The tested Ollama port is blocked by egress.
- All six complete live responses match Piglet exactly. All six filename, UUID
  and Immich-link variants agree. Unauthenticated data requests return 401.
- Completed frame-photo catalog matches Piglet exactly: 1,338 entries.
- Receipt bridge contains 4,137 fresh preparations (1,051,439,126 bytes). Its
  first-copy timeout was fixed by bounded pipelining; a subsequent scheduled
  refresh succeeded with zero copies, zero missing files and 1,338 frame photos.
- Completed video catalogs now work through the deployed HTTPS API: 4,017 videos
  in 2.84 seconds and 1,032 backfill videos in 2.45 seconds. The scoped planner
  settings apply only to that read-only transaction. Piglet's full video catalogs
  still time out near 20 seconds; the retained service was not changed.
- Independent authority acceptance passes all six cases, with zero lookup failures
  and correct unknown-asset behavior. Its separate `indexing_passed=false` is the
  known upstream Wikimedia-context omission; the saved cache hit is returned at
  lookup time. No producer repair is claimed.
- Real pod calls to `/v1/videos`, `/v1/catalog` and `/v1/photos` succeeded with
  model clients, HTTP clients and host commands instrumented to fail if invoked.
  All forbidden-call counters were zero.
- VPA `homelab-fleet` is recommendation-only; observed recommendation 203m CPU and
  250Mi memory. Current request remains 100m/128Mi, memory limit 512Mi.

The Immich-backed search and query-registry code is included in the running image,
but the API reports `search_configured=false` and returns HTTP 503
`search_not_configured` before compilation or registry writes. Seventeen local transport/validation tests pass. Four live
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
seccomp profile. The deployed egress policy permits the two database connections, DNS, Bonsai and
the native Immich HTTP service. Existing GET lookups never call the model client.
The dedicated native key is absent; the configuration guard prevents search calls.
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

## Retained verification

The [deployment receipt](video-summary-kubernetes-deployment.json) records the
actual image ID, Flux readiness/revision and disabled-search response. The
[acceptance receipt](video-summary-kubernetes-verification.json) contains only
aggregate checks and catalog observations; private cases remain outside Git.
The [model-free reader receipt](video-summary-model-free-verification.json)
records the instrumented real-data reads. `verify_k8s.py` continues independent
checks after a route failure; its overall comparison still reports Piglet's
unavailable full catalogs rather than hiding that baseline failure.

Native search activation remains separate: obtain explicit approval for the
`asset.read` key, provision it without committing credentials, then bump a public
`spec.template.metadata.annotations["video-summary.home/credential-generation"]`
value in the Deployment through Git/Flux. The new pod's init copy picks up the
key. Verify native case membership, semantic result limitations and API query-ID
replay before claiming search activation. Do not change default clients or stop
Piglet as part of this step.
