# Video summary Kubernetes qualification

## Deployment record

As of 2026-12-06, the Kubernetes implementation is in PR #500, based on the
standalone Poetry project from PR #499 (`861861d2`). The old Piglet socket and
its default CLI clients remain the production path. No client cutover, worker
change or old-service retirement is included.

- Built and registry-verified image:
  `ghcr.io/homeiac/video-summary-service@sha256:83fddcba960b6ca020fcf0555f8904385dc6d24372d21864fa6015e08ba63ad3`.
- Source for that image: `61241495be3c0ef777da989b8be25e575dee0382`.
- Dedicated read-only roles were provisioned in `photo_enrichment` and `immich`;
  the receipt publisher has writes only to the new receipt tables.
- Six transport/provenance tests pass; the locked Poetry install, compilation,
  Kustomize render and server-side resource validation pass.
- **Not yet deployed or live-qualified:** the Flux resources await merge. Entire
  Gates reports an account credit failure before its review agent ran; permission
  to proceed despite that gate has been requested.
- Receipt exporter installation is also unconfirmed: the inventory-backed Piglet
  SSH connection timed out during banner exchange, including a longer retry.
  Do not treat the receipt tables as populated or fresh until the exporter succeeds.
- The Piglet K3s node initially reported NotReady, then recovered to Ready. The
  documented API VIP (`https://192.168.4.79:6443`) worked without changing the
  user's shared kubeconfig, which points directly at Piglet's VM.
- The independent role-grant audit is blocked by a kubelet proxy failure: the API
  returned HTTP 502 while dialing Piglet VM port 10250. Role creation succeeded
  earlier, but the separate least-privilege audit has not passed yet.
- Six-case live parity, authorized HTTPS requests, Immich-link lookup and completed
  video/frame-photo catalogs have **not** passed yet. The API's no-model-call path
  is implemented and egress-restricted, but live enforcement remains to be checked.

## Address and callers

The intended stable HTTPS address is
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
seccomp profile. Only its two database connections and DNS are allowed out.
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
