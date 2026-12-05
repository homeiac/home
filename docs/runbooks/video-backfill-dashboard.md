# Video GPS and face backfill dashboard

Open [Video GPS and face backfill](https://grafana.app.home.panderosystems.com/d/video-gps-face-backfill).
Choose the backfill run. Six cards show the authorized candidate scope, refreshed
whole videos, confirmed location skips, remaining candidates, started work and
review rows. The two large line graphs show whole-video throughput and cumulative
publications by actual execution backend. Chunk throughput and active task claims
have separate graphs and units.

The observer uses the approved manifest, private Daft checkpoints and source-current
PostgreSQL publication records. A local completion marker alone earns no saved-video
credit. Skips, chunks and keyframes never inflate whole-video output. The current
backfill uses Piglet as its coordinator; external inference is not a local GPU job.
Unknown execution hosts remain unknown. The 15-minute rate counts distinct committed
outputs. Graph history starts when Prometheus first scrapes this observer; the first
total includes earlier saved outputs. No historical points are invented.

The face section has its own denominator. Keyframe eligibility and identity-sync
counts describe saved repair receipts, not guaranteed recognition of every face.
Missing Immich person links remain null. The observer never runs face recognition,
extracts media, invokes a model, or changes the queue. ETA stays unavailable while
the remaining candidates' GPS eligibility is unknown.

`video-backfill-health.timer` runs the independent read-only observer every 30
seconds on Piglet. It publishes `video_backfill.prom` to the existing node-exporter
textfile directory and an aggregate private report under
`/var/lib/household-video/coordinator-v1/video-backfill-health/current.json`.
Failed reads emit `up=0`; panels withhold values after two minutes or on failure.
The existing processing services are not restarted.

Repeatable commands, from the repository root:

```sh
python3 scripts/photos/rough-vision/generate_video_backfill_dashboard.py
python3 -m pytest scripts/photos/rough-vision/test_video_backfill_dashboard.py -q
python3 scripts/photos/rough-vision/install_video_backfill_monitor.py \
  --deployment PRIVATE_BACKFILL_DEPLOYMENT --output PRIVATE_INSTALL_RECEIPT
python3 scripts/photos/rough-vision/verify_video_backfill_dashboard.py \
  --profile BACKFILL_PROFILE --output PRIVATE_VERIFICATION_DIRECTORY
```

Keep manifests, source identities and deployment receipts outside Git. The generated
Grafana ConfigMap is committed with the photo-enrichment kustomization and delivered
through Flux. The verifier checks the exact served panel definitions, every instant
PromQL expression, and real range-query points for every line graph. Visual inspection
of the rendered dashboard is a separate check.
