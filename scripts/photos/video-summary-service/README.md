# Saved video summary service

Use the shared reader from the repository root. It returns the current saved
summary and its linked Immich, native index, and backfill evidence.

```sh
scripts/photos/rough-vision/video-summary 'FILENAME.mp4' --json
scripts/photos/rough-vision/video-summary 'IMMICH_ASSET_UUID' --json
scripts/photos/rough-vision/video-summary 'https://immich.app.home.panderosystems.com/photos/IMMICH_ASSET_UUID' --json
scripts/photos/rough-vision/video-summary list --job backfill --match 'FILENAME'
scripts/photos/rough-vision/video-summary photos --json
```

Other chats with the existing authorized homelab connection can run the same
commands from any checkout containing this project. The default output is a
readable summary. The JSON output includes the full evidence. Read
`consolidated_summary` first, then use the linked fields for clips, transcript,
people, GPS and cached places, native frames and poses, actions, and backfills.

## API

Piglet's systemd socket owns `/run/video-summary.sock`. Access to the socket
requires the existing authorized host connection. This service reads private
media metadata and has no TCP listener. This also lets it read the exact saved
evidence files on Piglet. Database requests are read-only. The service uses the
existing Immich/database access on that host.

| GET path | Query | Result |
| --- | --- | --- |
| `/healthz` | None | Listener health and API version. Data availability is checked separately. |
| `/v1/videos` | `video` with exact filename, UUID, or Immich link | All exact, source-current matches. Use the UUID to disambiguate duplicate names. |
| `/v1/catalog` | Optional `job=all\|library\|backfill` and `match` filename substring | Completed, source-current videos. |
| `/v1/photos` | `profile` of the deployed GPS and face backfill | Completed, verified backfill frame photos. The CLI supplies the current profile. |

Data endpoints return `{"api_version":1,"results":[...]}`. An empty array means
no match. An unavailable read returns HTTP 503. Per-section availability is
also preserved inside a result, including saved evidence and Immich lookups.
The CLI unwraps the array for scripts. These original GET endpoints trigger no model calls, ingestion work or Wikimedia requests.
The separately described natural-language search path has different model semantics.

Immich links are accepted directly. A future Immich client can call this
versioned API through an authorized transport. The deployment does not modify
the Immich web app.

## Extend and deploy

This is a standalone Poetry project. Keep source and version checks in
`video_summary_service/reader.py`, Immich joins in `immich.py`, and
transport in `api.py`. Extend `/v1` additively and update the independent
[acceptance criteria](../../../docs/runbooks/video-summary-acceptance.md) when
adding an authority or a returned evidence section.

```sh
cd scripts/photos/video-summary-service
poetry install
poetry run python -m unittest discover -s tests -v
python3 deploy.py
```

The installer deploys hash-addressed files on Piglet and changes only
`video-summary.socket` and `video-summary.service`. The host uses the existing
context Python and PostgreSQL library, service configuration, and private
Immich route. The socket starts on boot and activates the service on demand.
Run the executable acceptance check from the repository root after a rollout.

## Kubernetes reader (parallel qualification)

The Flux Deployment uses `https://video-summary.app.home.panderosystems.com`.
Set `VIDEO_SUMMARY_URL` to this address and `VIDEO_SUMMARY_TOKEN_FILE` to your
operator-provided, mode-0600 consumer token file when invoking the same CLI.
Without these variables, the CLI continues using the original Piglet socket.
All data endpoints require the token. `/healthz` only checks the listener.
LAN/Tailscale access and the existing wildcard certificate are required.

The pod queries PostgreSQL and Immich directly with dedicated SELECT-only roles.
It cannot access the Kubernetes API, SSH, host files or the public internet.
The deployed policy permits DNS, the two PostgreSQL services, and the existing
Bonsai and Immich HTTP services for the additive search routes; it does not
change inference workers or their resource allocations.
The existing registry pull Secret is copied into the dedicated namespace by the
operator. Neither that credential nor database/consumer secrets are committed.

`export_receipts.py` runs on Piglet every five minutes in a separate
`video-summary-receipts.timer`. It uses a receipt-table-only writer role, reads
registered preparation files and the same backfill receipts the old service
reads, and copies them into `video_summary_receipts`. The exporter retains the
host's existing authorized read route to the backfill pod; that privilege never
enters the API pod. No ingestion or backfill worker is modified.

The API validates the original preparation bytes, SHA-256 and source identity.
Copies whose source was not checked in the last 15 minutes are unavailable;
missing preparation bytes retain `saved_packet_unavailable`, and stale photo
catalog reads return 503. This is a bounded-freshness bridge, not independent
storage of the authoritative producer files. Immich remains a live read, and
nearby-place context comes only from the existing PostgreSQL cache. The known
upstream Wikimedia indexing omission remains separate from lookup correctness.

### Rollout and rollback

1. Run Poetry's tests. Push a branch to build the image with
   `.github/workflows/build-video-summary.yaml`; verify its immutable digest
   with `verify_image.py` and update both Deployment image fields.
2. Run `provision_k8s.py roles --state PRIVATE_DIRECTORY` as an authorized
   operator. It creates new roles and receipt tables transactionally, records
   completed phases, and refuses to rotate an existing role. Preserve the private
   state directory until provisioning finishes; never add it to Git.
3. Review and merge the manifest changes; Flux applies the namespace, Deployment,
   Service, private IngressRoute, NetworkPolicy and VPA. Run
   `provision_k8s.py secret --state PRIVATE_DIRECTORY` to provision the two
   operator-owned Secrets after the namespace exists.
4. Run `provision_k8s.py exporter --state PRIVATE_DIRECTORY`. This installs only
   the new exporter and timer, backing up prior exporter units on upgrades.
5. Reconcile Flux and run `verify_k8s.py --cases PRIVATE_CASES --token-file
   PRIVATE_DIRECTORY/consumer-token`. This checks the six exact responses,
   filenames, Immich links, complete video/frame catalogs, and the existing
   independent acceptance harness. It prints only aggregate results.
6. Record the deployed revision, digest, verification and outstanding failures in
   `docs/runbooks/video-summary-kubernetes.md`. Do not switch default clients or
   retire the socket service as part of qualification.

Use `K3S_API` for the operator scripts when overriding the laptop's API route;
for this cluster the documented kube-vip endpoint is `https://192.168.4.79:6443`.
This does not rewrite the shared kubeconfig. Kubernetes manifests use service DNS.

Rollback the new deployment with a Git revert and Flux reconciliation. Stop only
`video-summary-receipts.timer` and its oneshot service if the bridge is withdrawn.
Existing clients keep using Piglet. Keep receipt tables and credentials until
rollback is verified; dropping them is a separate cleanup. On Secret rotation,
roll out a new pod so the memory-only libpq files are refreshed.

The VPA uses the existing `homelab-fleet` recommender in recommendation-only mode.
Initial reader requests are 100m CPU/128Mi with a 512Mi memory ceiling; inspect
actual recommendations and largest catalog responses before changing those values.

## Natural-language search and query registry

Natural-language search and the query registry are active on the private Kubernetes
service. See the deployment record for current API verification.
Native Immich search is the first backend. No DuckDB index or custom PostgreSQL
media index is installed. The existing lookup endpoints remain the source for
saved-summary, preparation, transcript, pose and provenance details.

| Endpoint | Request / purpose |
| --- | --- |
| `POST /v1/search` | `{"query":"Videos whose filename contains EXAMPLE","limit":25}` compiles or reuses a definition, then returns results, query ID, revision and parameters. |
| `POST /v1/query` | `{"query_id":"RETURNED_UUID","revision":1,"params":{"originalfilename_like":"ANOTHER"},"limit":25}` executes the saved definition with new parameters. No Bonsai call. |
| `GET /v1/query-registry` | List current definitions; optional `limit` and `offset`. |
| `GET /v1/query-registry?query_id=UUID&revision=1` | Retrieve an immutable historical definition and its hash. Omit revision for the current head. |
| `POST /v1/query-registry` | `{"query":"..."}` registers without searching; add `query_id` and `expected_revision` to append an updated revision. Stale updates return 409. |
| `GET /v1/search-schema` | The exposed native fields and contract version. |

All routes require the same private consumer authorization. The convenience
client is `scripts/photos/video-summary-service/search`:

```sh
scripts/photos/video-summary-service/search 'Videos whose filename contains EXAMPLE'
scripts/photos/video-summary-service/search --registry
scripts/photos/video-summary-service/search --query-id RETURNED_UUID --revision 1 --params PRIVATE_PARAMS_JSON
scripts/photos/video-summary-service/search --registry --update --query-id RETURNED_UUID --revision 1 'Updated natural-language condition'
```

Responses distinguish `supported`, `best_effort` and `not_possible`. A supported
empty result is a valid search. Unsupported requests produce no media query;
partial searches disclose omitted conditions. Best-effort visual search ranks
video preview images, not complete video events. Its result is bounded top-K,
with no invented pagination or recall guarantee. Metadata search returns an
opaque `next_cursor`, accepted as `cursor` on the next request.

Bonsai receives only the client's query and the public search contract, not media
or search results. The service validates the native field/operator/type whitelist,
then deterministically extracts concrete values into typed parameters. String
pattern values are escaped as literal substrings. SQL, executable expressions,
caller-selected URLs, filesystem fields, asset-type overrides and trash-policy
overrides are not accepted. Queries search account-visible, non-trashed videos.
Named people/tags/albums currently require known UUIDs; name resolution and
relative date anchoring remain explicit gaps.

Definitions and their SHA-256 hashes are append-only in `video_summary_queries`.
A separate librarian role can write only this registry, never media tables.
Exact natural-language reuse is pinned to its saved revision. Replay with the
returned ID **and revision** preserves the definition; omitting revision chooses
the latest head. Results can change as the Immich library changes. A response's
`original_compilation_explanation` describes the initial request; `params` describe
the current execution. Updating parameter values does not silently rewrite history.

Only compilation of a new/updated intent calls Bonsai. Metadata replay and the
original lookup/catalog endpoints are model-free. **Immich smart text search may
compute an embedding even on query-ID replay**; `execution_model_calls` reports
this distinction. This is retrieval, not new media ingestion or summarization.

Before the search rollout, provision the library with `provision_query_registry.py`
and obtain explicit authorization for `probe_immich_search.py --provision` with
an authorized `--bootstrap-secret`. The latter creates an account-scoped
`asset.read` key, records it in the private state directory, and adds it to the
operator-owned runtime Secret. Do not copy the bootstrap key into the pod.
When existing API keys cannot delegate `asset.read`, an authorized owner can create
`video-summary-search-readonly` with only `asset.read` in Immich Account Settings.
`receive_immich_key.py --state PRIVATE_DIRECTORY` provides a one-use loopback form
that validates and saves the displayed key with mode 0600 without printing it.
Then use `probe_immich_search.py --provision --state PRIVATE_DIRECTORY` to install
the saved dedicated key; this does not need a bootstrap credential.
After credential provisioning, roll out a new pod through Flux so the private init copy
includes the new key. For future code updates, build and pin a new image. Re-run
native membership, registry reuse, original lookup acceptance and catalog checks.
`verify_search_api.py --cases PRIVATE_CASES --token-file PRIVATE_TOKEN` exercises
the authenticated natural-language endpoint, ID/parameter replay, pagination,
abstention, best-effort results, registry history and stale-update conflicts.
It retains synthetic registry entries and prints only aggregate checks.
`verify_search_replay.py --cases PRIVATE_CASES` then exercises the real registered
metadata definitions in the pod with the compiler forbidden and native metadata
HTTP calls counted. Query timeouts return HTTP 503 `search_unavailable`.

`probe_query_compiler.py` uses four synthetic intents; `verify_query_registry.py`
checks the actual PostgreSQL library with synthetic records and no media/model
requests. `probe_immich_search.py` checks native API latency and private-case
membership without printing identifiers. The experimental full PostgreSQL media
projection is isolated in `search_projection_experiment.py`; it is excluded from
the runtime image and is not an execution backend. See the
[native baseline and indexing gaps](../../../docs/decisions/immich-search-baseline/research.md).

Add native fields in `native_search.FIELDS`/`OPS` only after checking the deployed
Immich contract, with counterexamples for unsupported operators and malformed values.
Keep compilation in `query_registry.py`; change its contract version when meanings
change and append registry revisions rather than rewriting history. For a future
saved-evidence backend, first test bounded Immich candidate IDs against existing
source-bound PG reads. Add a projection/index only when a measured predicate needs
it, preserving source/version checks, missingness, access scope and refresh watermarks.
