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
