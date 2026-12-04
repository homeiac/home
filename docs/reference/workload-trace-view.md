# Pipeline graph and execution waterfall

Every executing workload must provide an executive-row drill-down to its pipeline
and a selected job's distributed trace. Preserve the six summary cards and two
backend charts; add a discoverable link/detail view, not another aggregate-duration
chart or a replacement overview.

## Two complementary views

- **Left: pipeline stage/dependency DAG.** Derive it from the selected pipeline
  contract, for example source/decode → pose → tracking → clip fan-out → enrichment
  → per-video join/publication. This example is not a mandatory media architecture.
  Hosts, services, workers and backends are attributes/filters, not replacement
  stage nodes. Distinguish declared dependencies from observed edges; planned,
  skipped, reused or unobserved stages must not appear executed. Retain the pipeline
  revision and edge evidence.
- **Right: execution waterfall.** Select a video, clip, task or attempt and show
  nested parent–child spans on a shared time axis. Expand actual operations inside
  stages: input reads, preprocessing, model/provider calls, persistence and readback
  where instrumented. Show durations, errors, stage/attempt identity and actual
  worker/backend attribution.

Reuse existing Grafana/Tempo trace facilities and supported graph adapters before
building a view. Grafana's trace node graph commonly groups services: enabling it
alone does **not** satisfy the pipeline-stage DAG requirement. An aggregate RED
service graph is a separate metrics-derived view requiring corresponding
service-graph metrics; it is neither a stage DAG nor the selected trace waterfall.

## Real causality and timing

Instrument real operations with the OTel SDK. Capture/extract W3C context across
the coordinator, queue, Daft/Ray worker, subprocess and publisher boundaries the
selected pipeline actually crosses. Similarly named spans without real parentage
or causal links do not establish propagation. One logical job need not fit in a
single synchronous trace.

Each retry needs distinct attempt/span identity. For asynchronous attempts and
fan-out/fan-in, retain producer/consumer context or span links to causal work;
do not force every child under the last finished clip or fabricate a synchronous
chain. Show observed overlap, waits, reuse and skips explicitly. Critical-path
elapsed time differs from summed parallel work: never sum overlapping children as
end-to-end latency or accelerator occupancy. Retain clock/skew and missing-span
limitations rather than silently repairing them.

Distinguish inclusive stage duration from exclusive/self duration. Compute known
child occupancy using the **union of child time intervals within the parent**,
not their sum, so parallel children cannot produce negative self time. Report
exclusive time only when child-span coverage and clocks support that calculation;
with incomplete coverage it remains unknown. This diagnostic gap does not stop work.

Client/provider request latency measures the client boundary. Remote queue,
prefill, inference and GPU time remain unknown without bound provider evidence.
An SDK/export probe proves only the operations in that probe, not instrumentation
of the production pipeline or execution of its entire inventory.

Keep opaque job/source-version/clip/task/attempt IDs and trace pointers in private
evidence and access-controlled trace attributes; keep metric labels bounded. Do not
export prompts, private media content, frame bytes, credentials, credential-bearing
URLs or authentication headers as span attributes. Trace-to-logs correlation is a
separate claim: verify its actual workload filters and results before advertising it.

## Required deterministic acceptance

The owner retains evidence during implementation; independent review during
implementation checks it separately. Reuse native records, Grafana APIs and the
trace backend, without another canonical workload store.

1. **Bind selection.** Retain pipeline/source revision, opaque job/attempt and
   relevant clip/task identity, trace IDs, datasource UID, served dashboard revision,
   exact query/time range and observation cutoff. The executive link must resolve
   to that selection, not an unrelated recent trace.
2. **Read the served backend.** Fetch each exact trace ID and pin response bytes.
   Check nonzero valid trace/span IDs, unique span identities, finite ordered
   timestamps, existing parent references or explicitly identified external parents,
   and an acyclic parent graph. Compare expected stage/handoff coverage with returned
   spans. Missing spans, links and timing boundaries remain explicit; three intake
   spans cannot certify downstream inference/publication.
3. **Check relationships.** Verify actual same-trace parent IDs. For linked async
   traces, fetch linked IDs and check job/attempt bindings. Challenge parallel
   branches, retry, error and skipped/reused work with retained real cases when
   available or identified offline fixtures. Fixtures validate checking logic only,
   not deployed adoption. Reject invented edges, retry double counting and
   overlapping-time sums.
4. **Check the DAG.** Compare stage nodes/edges with the selected pipeline contract
   and observed span/link evidence. Separate declared from observed relationships
   and expose unknown coverage. A service-only graph fails the requested stage view.
5. **Inspect the rendered waterfall.** Follow the actual executive drill-down to
   the exact trace in Grafana. Expand stage children; verify readable hierarchy,
   shared time axis, overlap, errors and worker/backend detail. Retain a timestamped
   screenshot/recording, selected trace ID and served response digest. Backend JSON
   alone is not visual acceptance; a mock image is not served evidence.
6. **Report scope honestly.** Track implemented, exported, backend-readback,
   rendered and full-pipeline coverage separately. An unavailable browser leaves
   visual acceptance open; a missing graph leaves that view open. Name the owner
   and next action without stopping healthy production or inventing a new approval
   gate for an already authorized rollout. No extra inference just to animate traces.

`check-dashboard-layout` checks overview geometry only; it does not check trace
propagation, graph edges or rendering. Keep this verification alongside its receipt;
do not claim an unimplemented trace checker passed. A local layout-test pass cannot
close this acceptance requirement.

References: [Grafana trace view](https://grafana.com/docs/grafana/latest/visualizations/explore/trace-integration/),
[Grafana node graph](https://grafana.com/docs/grafana/latest/visualizations/panels-visualizations/visualizations/node-graph/),
[OTel traces and span links](https://opentelemetry.io/docs/concepts/signals/traces/).
