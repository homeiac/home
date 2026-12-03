# Completed video evidence coverage

Retrieved 2026-12-03. Scope: describe already accepted completed/reused videos,
retain per-source coverage, and display it. No extraction, inference, claim changes,
new scheduler or replacement index.

Capability searches performed before implementation:

- `site.docs.daft.ai read_postgres partition SQL distributed UDF`
- `site.docs.ray.io macOS multi node cluster supported Linux Mac`
- Repository searches for stage manifests, action sidecars, native PG publication,
  existing textfile exporters, and the dashboard generator.

Official primary sources read:

- https://docs.daft.ai/en/stable/connectors/postgres/ — Catalog.from_postgres,
  table reads/appends, partitioned reads. Supports deriving coverage aggregates from
  an existing PostgreSQL relation without regenerating media/model evidence.
- https://docs.daft.ai/en/stable/distributed/kubernetes/ — distributed mode uses
  Ray head/workers. This matches the installed 0.7.26 deployment; it is not a
  separate native Kubernetes scheduler.
- https://docs.daft.ai/en/stable/distributed/ray/ — remote Ray Client/Jobs and
  set_runner_ray support distributed DataFrame execution.
- https://docs.ray.io/en/latest/cluster/getting-started.html — multi-node Ray
  support is Linux. A native Mac worker in a heterogeneous production cluster
  is not established by local macOS installation support.

Native representative probe: `inspect_coverage_contract.py` read the canonical
queue read-only. At epoch 1796313432 there were 4,042 complete + 5 reused videos.
Temporal stages have per-asset/source-version/stage/profile/reference/digest/
attempt bindings. Manifests use a payload SHA256 envelope. Sample records contain
relative frame paths and expected digests. Whole-video and ROI action sidecars
bind evidence_key to the joint payload; ROI filenames have a policy suffix.
The five historical reused jobs have no stage rows and their manifest paths are
not currently present on Piglet: preserve that gap rather than infer coverage.

Existing implementation sources inspected: native check_video_asset.py,
pg_index.py/pg_client.py, whole_video.py and roi_pose_evidence.py from the pinned
Mac release a4f91b0f, install_executive_metrics.py, generate_dashboard.py.
Whole-video actions are anonymous wrist-motion nominations, not confirmed semantic
actions or face identities. Empty valid receipts and positive observations must
remain distinct. Native frames are interval samples, not codec-keyframe proof.

Decision: reuse existing digest validation, coordinator-local filesystem access,
PG transactions and node-exporter textfiles; add thin coverage parsing and SQL/
dashboard integration. Daft is reused for PG analysis/distributed proof, not as a
replacement filesystem, native authority, or model. Filesystem checks must execute
where these files actually reside; K8s workers do not share Piglet host paths.
No custom scheduler, transport, retry engine, codecs or model pipeline is needed.

Adoption: existing collector costs one incremental metadata scan and a small PG
projection. It retains immutable per-generation reports and refreshes without the
Mac. Daft is already installed in immutable images; no new dependency/build is
required. Revisit if files move, source identity or receipt formats change, or a
distributed filesystem scan becomes justified by measured size/throughput.
