# Video enrichment health

Open [Video enrichment health](https://grafana.app.home.panderosystems.com/d/video-enrichment-health)
for failed or held work, expired worker claims, last saved progress, and task owners.
The existing Alertmanager notification route handles these alerts.

Piglet runs `video-enrichment-health.timer` every 30 seconds. The check reads one
PostgreSQL snapshot and writes its own Prometheus textfile. It never resets work,
repeats a model request, or stops workers. If the check fails, the dashboard reports
unknown health and the monitoring alert fires.

The private report is
`/var/lib/household-video/coordinator-v1/enrichment-health/current.json` on Piglet.
It lists up to 200 examples with task IDs, video IDs, owners, reasons and available
trace links. Aggregate counts cover all matching tasks. No media, captions or
personal names enter the metrics.

When an alert fires:

1. Find the failed stage and exact task in the private report.
2. Inspect its saved error and trace. An expired claim does not prove that the
   model request failed; it may have returned while the worker disconnected.
3. Recover an existing response or committed result using the same task identity.
   Do not resend an uncertain request just to clear the alert.
4. Verify that useful results resume and that unrelated workers keep progressing.

Counts have different units. A task can prepare a source, enrich a chunk or actor
batch, or summarize a video. Only the separate whole-video count represents
completed videos. Worker claims are not a process count. Missing host receipts
display `unknown`; inference running in the external provider is not attributed
to Piglet's or the Mac's GPU.

Generate the dashboard with `generate_health_dashboard.py` under
`scripts/photos/rough-vision`. Its ConfigMap and alert rules are deployed through
the existing photo-enrichment Flux configuration. Install or update the read-only
timer using `install_enrichment_monitor.py --config <existing plan>
--output <new receipt>`. This does not restart processing services.
