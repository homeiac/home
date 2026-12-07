# Video summary Kubernetes deployment

## Required update path

PR [#507](https://github.com/homeiac/home/pull/507) selects the service image
`sha256:5eb64c295caaac79b1daa6d6339ae6b39bcb8f637e2882e8a89972f3a38e4fc0`,
built from `cf3cbe3b144dbf485eca6b5771e2a089fc81b0dd` by
[CI run 47733373778](https://github.com/homeiac/home/actions/runs/47733373778).
The build passed 54 tests; independent review covered the identity and retirement
gates. The pre-rollout six-case source-authority check passed. These are build and
baseline receipts, not proof of live deployment or host retirement; those require
the runtime checks below after Flux applies the merged digest.

The PR #507 cutover completed on 2026-12-06 (America/Los_Angeles): Flux applied
merge `592529762c74319a93d482c3a23409ce7d410a78`, the reader became ready on the
pinned digest, all six independent source-authority cases passed, and the three
named/action/audio cases passed. The PR-reviewed retirement script stopped and
masked `video-summary.service` and `video-summary.socket` on Piglet and verified
that `video-summary-receipts.timer` remained active. Private runtime receipts are
retained in the workspace under `tmp/video-summary-single-k8s/`.

That release still composed identity-aware prose at read time. The subsequent
publication migration moves composition into a Kubernetes CronJob and stores
immutable exact-input revisions; the reader image switches only after warming
and live readback. See the service README for its staged PR-only rollout.

Kubernetes is the only serving runtime. All source and image-digest updates go
through a pull request, CI and Flux. The CLI defaults to the authenticated HTTPS
API and has no host-socket fallback. The direct host installers are retired.
The host receipt publisher is a source-data feed and must remain running; it is
not a second serving API. Rollback also uses a PR and Flux image-digest change.

The historical qualification below describes the earlier parallel deployment;
its instructions to retain the host API or keep clients on Piglet are superseded
by this policy. Append live cutover evidence only after the merged image is
verified and the old listener is disabled.

## Deployment record

As of 2026-12-06, PR #503 is merged at
`cd01f1754be7b38b56b31a153cc135fb3278f6b0` and Flux has deployed the reader in
namespace `video-summary`. It reuses PR #499's Poetry project (`861861d2`).
Piglet's socket and default clients remain active. There is no cutover, worker
change or old-service retirement.

- Running and registry-verified image:
  `ghcr.io/homeiac/video-summary-service@sha256:b2148ea83ed31059bb5afe6ea2fed0f0b43eb5ae875d522f8e8d869cbf48a09b`.
  Image source: `b7318862d18bd964eef8ce955620d1c8b188160b`.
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
- VPA `homelab-fleet` is recommendation-only; latest observed recommendation 25m CPU and
  250Mi memory. Current request remains 100m/128Mi, memory limit 512Mi.

The owner explicitly authorized a dedicated `asset.read`-only key on 2026-12-06.
It was created using the existing owner browser session, validated through
`/api-keys/me`, and stored in the operator-owned runtime Secret without logging
or committing its value. Existing worker credentials were not changed. Direct
native API qualification passed all six private filename memberships, metadata
pagination availability and bounded visual results. Metadata took 0.236 seconds;
visual search took 21.778 seconds. An earlier operator-only visual probe timed
out; no inference worker settings were changed. See the
[native receipt](../decisions/immich-search-baseline/evidence/native-live.json).

Credential generation `1` activated this key through Flux. The deployed API reports
`search_configured=true` and an authenticated metadata search returns HTTP 200.
All 36 authenticated service search/registry checks pass: six exact native case
memberships, exact-text reuse, ID/revision replay, changed parameters, metadata
pagination, unsupported abstention, partial omissions, visual best effort,
immutable history, pinned text bindings, stale-update 409 and registry listing.
New exact-filename requests took 3.229–4.509 seconds; the visual query took
23.706 seconds. These are observed samples, not an SLO or a recall guarantee.
Real pod replay with the compiler forbidden made zero compiler calls and exactly
two native metadata calls, including changed-parameter membership. Eighteen
transport/validation tests pass. Upstream query timeouts now return structured
HTTP 503 `search_unavailable`, not a silently closed connection.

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
The dedicated native key grants only `asset.read`; it cannot mutate Immich or create keys.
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
It checks current source-bound preparation, filename/UUID/link agreement,
completed video/backfill/frame-photo catalogs, and invokes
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
actual image ID, Flux readiness/revision and enabled-search response. The
[initial acceptance receipt](video-summary-kubernetes-verification.json) preserves
the earlier image and timing baseline. The [post-activation compatibility receipt](video-summary-kubernetes-post-activation.json)
repeats all six full-response and identifier checks, confirms independent authority
acceptance and frame-photo parity, and retains the two Piglet full-catalog failures
in its overall `passed=false`. K8s returns both full video catalogs successfully.
These are aggregate checks only; private cases remain outside Git.
The [search acceptance receipt](video-summary-search-verification.json) records
the 36 successful API checks. The [registry replay receipt](video-summary-search-replay-verification.json)
records real metadata replay with Bonsai forbidden.
The [model-free reader receipt](video-summary-model-free-verification.json)
records the instrumented real-data reads. `verify_k8s.py` continues independent
checks after a route failure; its overall comparison still reports Piglet's
unavailable full catalogs rather than hiding that baseline failure.

For future authorized key rotation, provision the replacement without committing
credentials, then bump a public
`spec.template.metadata.annotations["video-summary.home/credential-generation"]`
value in the Deployment through Git/Flux. The new pod's init copy picks up the
key. Verify native case membership, semantic result limitations and API query-ID
replay before claiming search activation. Do not change default clients or stop
Piglet as part of this step.
