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
The CLI unwraps the array for scripts. No model calls, ingestion work, or
Wikimedia requests are triggered by the service.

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
It cannot access the Kubernetes API, SSH, model servers, host files or the public
internet. Its egress policy permits only DNS and the two PostgreSQL services.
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
