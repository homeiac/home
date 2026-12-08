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

Kubernetes is the only serving runtime. The default client route is
`https://video-summary.app.home.panderosystems.com`; set
`VIDEO_SUMMARY_TOKEN_FILE` to the existing operator-provisioned private token
file. There is no SSH/socket fallback. Source updates, image builds and digest
changes must go through a PR and Flux. Host installers are retired.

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

### Saved photo faces, actions and backfill candidates

`POST /v1/search` also accepts natural-language requests such as “Find photos with
named faces and explicitly linked individual actions, with counts” or “List
potential photo backfill gaps with counts by reason.” The registered `photo_actions`
provider replays through `POST /v1/query` with `view=matches|gaps`,
`coverage=any|all` and an optional fixed gap reason. Counts accompany every page.
`any` requires at least one named face with an explicit action; `all` requires
every visible face to be named and linked. The response separates these counts.

The provider reuses `action-residual-reader-v1` assertions from the photo reader,
including its corrections, actor and recipient roles and withholding rules. It
does not reinterpret captions, assign an action to everyone in a photo, or run
media inference. This particular saved query index is SQLite; the older general gallery
uses DuckDB/Parquet. The API's derived query tables are PostgreSQL.

Counts and keyset pages run in one read-only native Immich transaction. Source
reference checksum and available modified-time/size fields, owner/library scope,
visibility, exact face IDs and boxes, current names and same-photo target roles
are checked before an action qualifies. Renames are live. A changed target makes
the entire action unresolved. No media or credentials are copied to serve a query.
The isolated `photo_action_queries` schema contains only derived saved evidence;
the service has SELECT only. Native Immich tables are never modified.

`saved_scope_photos` is the imported photo-reader inventory, not the entire Immich
library. `current_visible_photos` is its currently authorized, available subset.
Counts are distinct photos. Gap reasons overlap. `no_native_faces` means unknown
face coverage, not that a photo contains people or requires inference.
`face_action_coverage_complete` concerns the returned face/action checks only;
it is not a producer completion receipt or proof that an identity is correct.
The response reports its saved evidence cutoff, source profile and immutable
snapshot. Canonical OpenLABEL publication and original byte rehashing are not
asserted by this reader projection.

After the source PR is merged, compose the existing producer's read-side sync
with the reusable importer:

```sh
python import_photo_actions.py --pr SOURCE_PR \
  --root PRIVATE_PHOTO_READER_ROOT --index PRIVATE_ACTION_INDEX \
  --projector EXISTING_ACTION_RESIDUAL_INDEX_SCRIPT \
  --planner-code EXISTING_FROZEN_PLANNER
```

The importer validates the exact merged operator/schema/provider, preserves the
source planner's routed correction rules, and atomically appends normalized,
indexed rows with a compare-and-swap head update. Replaying identical evidence is
idempotent. No source jobs or queues change. New producer evidence and corrections
reach this API on the next sync/import; requests never silently rebuild the index.
Kubernetes is the only API runtime. Existing resource requests and VPA remain in
force. Deploy the verified image digest through the normal manifest PR/Flux path.

`verify_photo_action_queries.py` executes both natural-language requests, checks
counts, replays their registered definitions without model calls and verifies a
second non-overlapping page. It reports first-call and replay timing separately.
Use `--output PRIVATE_PATH` only for an explicitly retained private receipt.

`run_postgres_tests.py` runs the service suite with a disposable PostgreSQL fixture
and removes its database files afterward. Tests cover counts, paging, exact actor
and target joins, scope revocations, identity updates, stale evidence and geometry.

This is a standalone Poetry project. Keep source and version checks in
`video_summary_service/reader.py`, Immich joins in `immich.py`, and
transport in `api.py`. Extend `/v1` additively and update the independent
[acceptance criteria](../../../docs/runbooks/video-summary-acceptance.md) when
adding an authority or a returned evidence section.

```sh
cd scripts/photos/video-summary-service
poetry install --extras highlights
poetry run python -m unittest discover -s tests -v
```

Open a PR for code changes. CI tests the service and builds its immutable image.
Update both image references in a reviewed manifest PR; merge and reconcile Flux.
`deploy.py` and `install_release.py` intentionally refuse host installation.

## Kubernetes reader

All data endpoints require the existing consumer token. `/healthz` checks only
the listener. LAN/Tailscale and the existing wildcard certificate are required.
Default clients use Kubernetes; missing credentials or failed requests are errors.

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

Consolidated summaries are published as immutable PostgreSQL revisions by the
Kubernetes `video-summary-publisher` CronJob. Publication reuses retained evidence
and the existing deterministic composer; it performs no model inference. A
revision binds the exact current input fingerprint and composer source version,
including whole-video/child results, face IDs/names/geometry, pose/action evidence,
GPS and audio. Whole-video and chunk outputs are stored atomically. Changed
evidence selects a different revision; reads never compose or write a replacement.
Missing revisions are explicitly `pending`, and unavailable inputs are withheld.
Current evidence is captured from pipeline and Immich reads, not a global
cross-database transaction; the API applies only a publication matching that same
captured object. Source/identity changes after capture are observed on the next read.

For the publication migration, first merge the source and pinned publisher image
through a PR while leaving the reader Deployment on its existing image. Run
`provision_publications.py --pr MERGED_PR` to apply the exact reviewed schema and
generate the isolated runtime writer identity inside Kubernetes. No existing
credentials are rotated or saved locally. The publisher has INSERT/SELECT only
on its derived schema; the API reader has SELECT only. Flux starts the CronJob
with database/DNS-only access. Inspect its completed run counts, failures and
duration, warm coverage and source-authority acceptance before a second PR changes
the reader image. `verify_publication_reads.py --cases PRIVATE_CASES` proves real
deployed reads succeed with composer, identity binder and publisher calls forbidden.

`python -m video_summary_service.coverage` reads the entire current catalog through
the candidate API in a dedicated read-only Kubernetes Job before activation. It
reports `current`, `pending`, `input_unavailable`, invalid outputs and failures
separately, including unavailable authority statuses and forbidden-call counters.
It checks the ending catalog membership too; additions or removals reject a full
coverage claim. Its observations span the reported interval, not an atomic global
snapshot. The Job reads one packet at a time and uses its own memory limit and
reader credentials; never run a bulk scan inside the production publisher or API
container. `check_current_publications.py --job video-summary-coverage-REVISION`
reads native Job status and logs. Interrupted checks are incomplete and must be
rerun through a new reviewed Job revision. Historical revision totals from
`check_publications.py` are progress information, not current coverage.

The first bulk verification shared the publisher's 1Gi limit and ended with an
OOM kill. The native publisher retry also exceeded 1Gi without verification.
The live publisher VPA subsequently recommended 977m CPU and about 2.63Gi memory.
The publisher requests 1 CPU and 3Gi with a 4Gi limit, retaining four workers;
this recovery setting still requires a complete native run and memory readback.
Existing immutable publications survive retries. The coverage Job
must use separate reader-only configuration, database/DNS-only egress, a bounded
deadline and no automatic retries. Deploy its verified image through PR/Flux.

All service and batch containers have explicit CPU/memory requests. The reader,
publisher CronJob and isolated coverage Job each have a VPA using the cluster's
`homelab-fleet` recommender. New policies follow its recommendation-only default;
request changes remain reviewed GitOps changes. Verify both deployed policy
coverage and available recommendations, which are separate observations. Read
native memory peaks and OOM counters with `check_publication_memory.py`.

CronJob template updates do not replace active Jobs. To adopt a reviewed release
without waiting for an obsolete batch to finish, use `roll_publication_job.py
--pr MERGED_DIGEST_PR --job NATIVE_JOB_NAME --from-image OLD_DIGEST_IMAGE
--expected-image NEW_DIGEST_IMAGE`. It requires the exact operator in that merged
PR, the replacement image already applied to the native CronJob, and an active
old Job owned by that CronJob. Deletion uses both UID and resource-version
preconditions, permits normal pod termination, and waits for native cleanup.
The CronJob starts its next scheduled batch; the operator never creates a Job or
modifies stored revisions. This is a rollout step, not proof of warm coverage.

For a small selected refresh, `refresh_selected_publications.py --cases PRIVATE_CASES`
passes 1–20 deduplicated UUIDs on stdin to the already deployed publisher CLI using
one worker. It validates the actual named publisher container and immutable image;
it neither installs code nor changes the inference queue. Preserve its final run
receipt, then verify the saved reads. Use `verify_publication_reads.py --publisher
--cases PRIVATE_CASES` before reader cutover; it verifies the exact current publisher
image and forbids composition, identity binding and writes during repeat reads.
Runtime credentials stay inside Kubernetes.

Named actions must appear in the saved narrative, not only in sibling fields or
face overlays. When a group is only partly identified or the camera switches
between people, the composer uses each independently bound actor action and saved
setting. It retains the original description and leaves unidentified participants
unnamed. Whole-video and chunk narrative projections are persisted together.

For this payload-format change, `upgrade_named_publications.py` runs the exact
deployed publisher's `publication_upgrade` module. It accepts only the pinned
preceding composer format, verifies payload digests, and appends new revisions
with unchanged input/source bindings. Conflicting writes fail; normal reads still
require an exact current-input fingerprint. This reuses saved evidence instead of
recapturing the catalog. Verify selected normal reads before API cutover.

Regression acceptance includes a partly named group, different named people in
different samples, unavailable/conflicting identities, and review-withheld actions.
`verify_local_overlay.py --expectations PRIVATE_JSON` checks required/forbidden
phrases in each actual visible narrative, plus the saved named actions and face
labels in every clip. Names present elsewhere in the payload do not satisfy it.

The native CronJob owns scheduling/retries and forbids scheduled overlap; duplicate
manual jobs are idempotent because revisions are INSERT-only with payload-conflict
checks. A composer source change automatically produces a new composer version.
Retained raw inference and upstream queues remain unchanged.

Each publication or saved read computes the full captured-input fingerprint once
and reuses that key for its database checks; there is no cross-request fingerprint
cache. Publisher `publication_stage_error` events identify the failing component
and elapsed time of the enclosing capture/connection/publication operation without
logging exception text, SQL parameters or video IDs. Composer source changes still
require warming the new version before switching the reader, even for a pure
fingerprinting optimization; no raw inference is repeated by that warmup.

1. Open a source PR and pass the service, identity, highlights and transport tests.
2. Build the PR head using `.github/workflows/build-video-summary.yaml` with
   `workflow_dispatch`, or use the master build after merging the source PR.
3. Verify the immutable image with `verify_image.py`. Update both Deployment
   image fields through a PR; never apply or patch the Deployment directly.
4. Merge the reviewed digest change, reconcile Flux with `rollout_k8s.py`, and
   verify the actual running image plus normal authenticated reads. Record the
   deployment evidence in the runbook.
5. After verifying the replacement, run the PR-reviewed `retire_host_api.py`
   with `--pr MERGED_PR --expected-image IMAGE_AT_DIGEST --cases PRIVATE_CASES
   --token-file EXISTING_CONSUMER_TOKEN_FILE`. It verifies the merged script and
   manifest, ready pods and independent source authorities before stopping and
   masking only the old API units. Original units are backed up on Piglet.
   It removes only the old serving socket/service, preserving the receipt feed.

Existing database roles, runtime Secrets and the receipt publisher remain in
place. `provision_k8s.py` is for explicit credential/data-feed provisioning, not
an alternate API deployment path. No credentials are committed or rotated by a
normal release.

Use `verify_enrichment.py --cases PRIVATE_ENRICHMENT_CASES --token-file
EXISTING_CONSUMER_TOKEN_FILE` to check named narratives/actors, saved audio
status and optional likely-rubbing evidence through the normal API. Cases stay
private and contain `asset`, `expected_name`, `audio_status`, and optional
`likely_rubbing: true`; the report prints only numbered checks.

Use `K3S_API` for the operator scripts when overriding the laptop's API route;
for this cluster the documented kube-vip endpoint is `https://192.168.4.79:6443`.
This does not rewrite the shared kubeconfig. Kubernetes manifests use service DNS.

Rollback is another PR changing the Kubernetes image digest followed by Flux.
Do not restart the retired host API. Keep the receipt publisher running because
it supplies the Kubernetes reader's source evidence.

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

## Named summaries, interaction evidence and audio

The publisher resolves generic actor wording through current, same-frame Immich
face/body evidence and persists it before normal lookups. `identity_resolved` retains exact binding evidence and the
original model wording. The overall narrative, actions and chunk descriptions
use the resolved names. Conflicting names and ambiguous people remain unresolved.
Counted or generic plural subjects can name groups of any size when every cited
body has one identity and the same people are verified across all cited frames.
Track IDs may change between samples; original-video membership alone is insufficient.
Shared actions retain the verified group, while individual action fragments carry
only their bound actor's name. `consolidated_summary.actions` includes the saved
scene, actor and chunk claims instead of reporting no actions when only those
rough-indexer claims exist. The diagnoser separately checks group narrative,
shared-action and actor-action preservation under `summary_composition`.
Saved statue-contact and measured-movement evidence is returned under
`consolidated_summary.statue_interactions`; recall-oriented classifications say
`likely_rubbing` and retain their thresholds and uncertainty.

`consolidated_summary.audio` exposes saved transcript segments and ASR outcome.
`no_speech_detected` is a model assessment, not proof of silence. Missing and
uncertain transcripts remain distinct. No lookup reruns transcription.

## Local highlight client

Install the `highlights` Poetry extra and FFmpeg locally, then run
`scripts/photos/rough-vision/video-highlight --asset UUID --format both --output PRIVATE_DIRECTORY`.
The reusable client reads summaries from Kubernetes and retained source media
through the existing inventoried storage read route. It produces portable HTML
and a silent MP4 teaser. Original playback retains source audio; the HTML also
shows saved transcripts or their explicit ASR status. Local rendering is a
client operation, not another serving API or deployment route.

For original video playback with browser JavaScript overlays, use the local
thin slice:

```bash
scripts/photos/rough-vision/video-highlight --asset UUID --format video-html --output PRIVATE_DIRECTORY
```

Open `PRIVATE_DIRECTORY/highlight.html` in a browser. This mode reads the saved
summary and the SHA256-verified original video only; it does not fetch retained
frame JPEGs, rerun inference, or require FFmpeg. Saved face labels and poses use
the recorded timestamp, crop, rotation, and coordinate transform. Unknown
display geometry hides overlays. Observations are held for at most 0.5 seconds,
then hidden until the next saved sample; no pose interpolation or new identity
assignment occurs. Native controls retain original audio, and saved transcript
segments/status pass through from `consolidated_summary.audio` unchanged.
The local output is private, self-contained HTML plus a source receipt.

`verify_local_overlay.py PRIVATE_DIRECTORY/highlight.html --channel chrome --screenshot PREVIEW.png`
checks the local prototype with an already installed Playwright/Chromium, using
an isolated temporary browser profile. It exercises playback, saved-sample
seeking, overlay controls, gap handling, and the mobile layout.
Original codec support depends on the browser: HEVC originals need a browser
with HEVC decoding (the installed Mac Chrome works; bundled headless Chromium
may decode only audio). The thin slice does not transcode originals.

### Kubernetes original-video overlay endpoint

`GET /v1/highlights?videos=UUID[,UUID...]&format=html` uses the same video overlay
renderer with the existing API bearer authentication. It accepts one to six
exact source-current video IDs and returns a portable HTML attachment with
`Cache-Control: no-store`. `mp4` and `both` are local CLI teaser formats, not
supported endpoint formats. One export runs at a time; concurrent exports return
409. Inputs are bounded to 300 saved samples, 64 MiB per original and 100 MiB
total media. Temporary server artifacts are removed after every success/failure.

The existing Kubernetes reader enables this with `VIDEO_SUMMARY_ENABLE_HIGHLIGHTS=1`,
is pinned to Piglet, and reads the existing VM mount `/mnt/gphotos/library`
read-only at `/local-3TB-backup/gphotos/library`. There is no SSH inside the
service, no retained-frame share, and no inference or database update during
rendering. Deployment changes follow the source PR → CI image → pinned manifest
PR → Flux route. Reader CPU/memory requests and its existing VPA remain explicit.

Use the existing `VIDEO_SUMMARY_TOKEN_FILE` with the reusable API download client:

```bash
python3 scripts/photos/video-summary-service/download_highlight.py --asset UUID --output PRIVATE_DIRECTORY/highlight.html
```

Repeat `--asset` for a playlist. This client checks unauthenticated access is
denied, verifies the returned video selection and download headers, then saves
the HTML locally without retaining credentials or contacting a media host.
The renderer takes face coordinates and names directly from current, source-linked
Immich records, independently of the summary's people projection. Missing records
or incompatible sample geometry fail the export instead of silently omitting
named face boxes; a verified record with no named faces remains a valid empty result.
Verify actual browser label drawing with `verify_local_overlay.py FILE.html
--channel chrome --require-name NAME` (repeat `--require-name` for each expected name).
`check_highlight_runtime.py --vm-mount` checks the existing read-only VM mount
before rollout; without the flag it checks the deployed reader's requests,
VPA, cgroup peak/OOM counters, and temporary-file cleanup.
## Evidence diagnosis: natural language to deterministic checks

`POST /v1/diagnosis` accepts `{"query":"Why are face boxes missing for EXAMPLE.mp4?"}`.
It compiles or reuses a **diagnosis-category registry definition**, then executes
its validated video identifier and check list. The model receives only the
request and the diagnostic contract, never the evidence. It cannot supply the
diagnosis, SQL, repair actions or arbitrary checks. Missing identifiers and
unsupported requests abstain without running evidence queries.

The same plans are available through the existing registry:

- `POST /v1/query-registry` with `{"category":"diagnosis","query":"..."}` registers without executing.
- `GET /v1/query-registry?category=diagnosis` lists registered diagnoses.
- `POST /v1/query` or `/v1/diagnosis` with `query_id`, `revision` and `params`
  replays the saved plan without a model call. Parameters contain `video` and
  `checks`, for example `{"video":"EXAMPLE.mp4","checks":["faces","people","artifact"]}`.
- Updates use the existing `query_id` plus `expected_revision` contract. A query
  cannot change categories. Existing definitions default to category `search`.

Both routes require the existing bearer authorization. New or updated natural
language invokes Bonsai; deterministic execution uses only saved evidence and
bounded, read-only PostgreSQL/Immich queries. It performs no inference, queue
changes, summary publication, media fetching or automatic repairs. Registration
writes only the existing query registry. No new database or deployment is used.

Each finding returns a stable `code`, `check`, `layer`, `verdict`, evidence counts
or digests, and an explanation. Verdicts distinguish `gap`, `pending`, `pass`,
`absent` and `unknown`. A gap identifies a proven mismatch at a boundary, not an
invented causal explanation. `confirmed_gap_layers` summarizes those boundaries.

Checks cover native face completion versus person assignment, authoritative face
coordinates/names/location versus service output, native action/pose reads,
saved summary identity/location/action/pose/transcript preservation, publication
freshness, and delivered artifact metadata. Missing preparation links do not
prove failed face ingest. Unknown life stage or absent speech does not establish
whether a producer failed, abstained, is queued or was never run; those cases
remain unknown until its task/receipt is checked. Reads across databases are not
globally atomic; a changed source is reported as unverified, not a reader defect.

To check a delivered HTML file, the local client extracts its JSON metadata and
sends a bounded manifest of source bindings, feature counts and hashes. It never
executes its JavaScript or sends video bytes, face coordinates or names:

```sh
python3 scripts/photos/video-summary-service/diagnose_video.py \
  --query 'Why are face boxes missing for EXAMPLE.mp4?' \
  --html PRIVATE_HIGHLIGHT.html --asset IMMICH_UUID
```

The optional `artifact` manifest can also accompany either execution endpoint.
It is client-reported artifact evidence, not proof of browser drawing. Different
source revisions are rejected as a comparison. Differences from current render
metadata identify the artifact boundary; without historical input and renderer
provenance, the classifier does not pretend to distinguish an old snapshot from
an old renderer bug. Custom display aliases or selections may also explain a
metadata difference. Canvas visibility, seeking and decoding require a separate
browser check and are explicitly reported as unobserved by this classifier.

# Publication read indexes

`provision_read_indexes.py --pr NUMBER` installs the exact merged PR's online
lookup indexes through the existing Kubernetes database route. It checks native
index validity and leaves all evidence, task state and model outputs unchanged.
Run it after merging the migration PR; concurrent builds keep source writes open.
An interrupted invalid build is reported for explicit repair. Use `--repair-invalid`
to rebuild only an idle invalid index whose exact definition matches this migration;
valid, foreign and actively building indexes are never dropped. Concurrent builds
may wait for existing source transactions, with a five-minute lock-wait bound.
The operator holds one native session advisory lock across inspection, repair,
creation and validation. It rechecks the same index OID/state before repair;
`verify_index_session.py` checks session reuse, contention and release without DDL.

`diagnose_publication_reads.py --cases PRIVATE_CASES_JSON` reports database resource
signals, existing indexes and a sanitized query plan. `compare_publication_reads.py
--cases PRIVATE_CASES_JSON --limit 2` measures actual read stages and bounded query
plans. Outputs are private diagnostic artifacts. These probes perform no composition,
model calls or publication writes. The optional `--settings default hash` compares
planner settings within read-only transactions; it does not change server settings.

## Composable people highlights

Three independent API operations serve this workflow. No endpoint resolves names,
selects videos and renders an artifact in one operation:

1. `GET /v1/people?names=G,Nikhil` resolves exact, case-insensitive current Immich
   labels. Ambiguous labels return all matches and are never guessed.
2. `GET /v1/catalog?people=UUID,UUID&limit=3` intersects current named frame faces
   with source-bound frame/video links. It validates existing saved summaries and
   actual overlay geometry, then returns a small randomized page with
   saved named actions and face coverage. It returns video IDs, selection
   evidence, exclusions and parameters for the next API. Original-video face
   membership alone cannot qualify a video for a face-box slideshow. An insufficient
   result is explicit; the endpoint neither backfills nor composes summaries.
3. `GET /v1/highlights?videos=UUID,UUID,UUID&format=html` remains the independent
   exporter. It rereads current evidence and checks original media digests.

The catalog enforces the existing per-file, total media and retained-frame export
budgets. Pages inspect at most the requested `limit` (1–6) with one selection request at
once. `total_count` counts matching face-identity candidates before saved-summary
validation; `next_cursor` preserves the random order while advancing the page.
Selection reserves an equal share of the remaining media/sample budget for each
requested clip, so one large first candidate cannot crowd out the rest of a collection.
`count_only=true` returns the count without reading any per-video saved summaries.

Legacy imported frame rows can omit geometry even after native face processing
finishes. The input reader recovers missing geometry, source hash, frame hash and
time only from a unique current face receipt matching the video, source version,
binding, sample ID, frame digest and exact timestamp. Conflicting values are never
overwritten. Recovered rows carry `metadata_recovery` provenance; diagnosis checks
them against independently read receipts. This changes the publication input key
only for affected videos: the existing publisher then persists the corrected
named summary. Complete modern rows keep their existing publication keys.

The saved video narrative names known people and collects already-bound actions
from its exact child revisions, including when the whole-video actor list is empty.
It never assigns anonymous scene actions to every visible person. The HTML shows
people without individually linked actions separately from face-backfill completion.
Native boxes crossing an image edge are clipped for display without changing
authoritative coordinates or identity links. Wrong image extents and invalid or
fully off-image rectangles remain errors. See the existing
[acceptance/backfill gap matrix](../../../docs/runbooks/video-summary-acceptance.md#best-effort-summaries-and-remaining-backfill-work).

For this narrative revision, `publication_upgrade` migrates the immediately preceding
saved payloads using their existing named identities and resolved child actions.
It preserves input hashes, immutable source bindings and all other evidence. Its
output must match a fresh composition exactly. Deploy the publisher first, run
`upgrade_named_publications.py`, then pin the reader through PR/Flux after readback.
Excluded page entries carry their reason and face-backfill status. Source changes
between requests can change page membership; this is not a frozen catalog snapshot.
Each page also has a 60-second inspection budget. A slow individual
read is excluded explicitly without discarding other verified results. Discovery
failures return a distinct component and error type. Selection uses the existing
read-only database roles and never reads media bytes.
The exporter alone reads media. Source changes between operations fail closed.

The thin client only passes output from one API to the next:

```sh
VIDEO_SUMMARY_TOKEN_FILE=/path/to/existing/consumer-token \
  scripts/photos/video-summary-service/people-highlight \
  --people 'G,Nikhil' --count 3 --output /private/tmp/highlights/slideshow.html
```

The client performs no selection, ranking, inference or rendering locally. It
refuses ambiguous person matches, fewer than the requested videos, and overwrites.


### Face-backfill completion and people lookup index

`/v1/videos`, the people-filtered catalog, and exported slideshows include
`face_backfill`: `complete`, `incomplete`, or `unknown`, plus retained, completed,
and remaining frame counts. This uses the same source-current detection and
recognition receipt rule as the diagnoser/dashboard. Named face boxes alone do
not establish completion. Processing completion does not guarantee that every
face has a person assignment. Status is read metadata; it does not recompose or
invalidate a saved narrative.

People discovery uses native UUID equality and the online covering index in
`kubernetes/people-catalog-indexes.sql`. After its PR is merged, install it with
`provision_read_indexes.py --pr PR_NUMBER --people-catalog`. The operator checks
its exact merged source/DDL, holds the existing session lock, builds concurrently,
and verifies the native definition and readiness. Use
`inspect_people_catalog.py --people UUID,UUID --analyze` to inspect sanitized
plans, indexes and actual bounded read timings; it prints no media or credentials.


The thin client follows catalog cursors only until the requested number of ready
videos is returned. It passes the API's remaining `frames`/`bytes` export budgets
to the next page; the API remains responsible for eligibility. It does not fetch
or rank the whole result set. Example count request:
`GET /v1/catalog?people=UUID,UUID&count_only=true`. To continue a page, pass its
`next_cursor` as `cursor` with the same people and the desired `limit`.

### Saved video face/action counts and candidate gaps

The `video_actions` provider composes the saved video index with the existing
query registry. It is independent of `photo_actions`. Ask `/v1/search`:

- “Find videos with named faces and explicitly linked individual actions; return counts and a page.”
- “List potential video face/action backfill gaps, counts by reason, and a page; do not run backfill.”
- “Find videos with individually linked actions where face backfill is complete.”

The registered plan has `view=matches|gaps`, `coverage=any|all`,
`gap=all|query_index_pending|face_backfill_unknown|face_backfill_incomplete|no_retained_faces|unnamed_face|missing_individual_action|saved_summary_missing|saved_action_link_unresolved|missing_openlabel_mapping`,
and `face_backfill=any|complete|incomplete|unknown`. Use the returned query ID,
revision, params and cursor with `/v1/query`. Unsupported person/date/place/action
filters are not silently omitted.

Counts describe distinct source-current committed videos. Eligibility uses saved named-person coverage and explicit actor-action links in
the current saved publication; it does not rescan frame detections during search. The service
uses retained face assignments and separately read current Immich labels; it
reports that boundary explicitly. It does not rerun recognition or infer actions
from a shared scene. Free-text actor actions remain useful even when their
OpenLABEL mapping is absent; that absence is exposed as a candidate backfill gap.

`verify_photo_action_queries.py --media videos` verifies natural language,
deterministic replay, counts, completion status and disjoint pages using only the
HTTPS API. `--media photos` (the default) runs the same acceptance flow for photos.

For the photo count path, `provision_action_query_indexes.py --pr MERGED_PR`
installs the reviewed covering indexes online through Kubernetes and verifies
native index definitions. It changes no native rows, credentials or queues.

Video query facts are maintained by the separate `video-action-index` Kubernetes
worker (every two minutes). It projects changed saved receipts with optimistic
receipt/version comparisons and publishes small per-video/person coverage totals.
API reads check current source bindings and current person labels, returning
original video links. `evidence_as_of` identifies the saved projection checkpoint.
A partial refresh or checkpoint older than ten minutes withholds matches as a
service freshness gap, with unknown face-backfill status. The worker processes
at most 4,096 changed rows per type per run, uses one database worker, limits
statements to 15 seconds and publishes coverage atomically. It neither calls
models nor composes summaries. `query_index_pending` and
`counts_complete=false` identify index lag separately from missing ingestion.
Video cursors use live UUID keyset pagination; counts may advance between pages.

After the source PR merges, `provision_video_action_index.py --pr MERGED_PR`
installs the isolated derived schema, restricted grants and online native-header
indexes. Promote `kubernetes/action-index-worker.yaml` to Flux only with the
verified image digest built from that source. It already declares requests, VPA
and database-only networking. No temporary media or local database copies are used.
