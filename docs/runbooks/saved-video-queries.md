# Saved video queries and tracking animations

These commands use the existing inventory-based Piglet SSH transport and protected
PostgreSQL service. They read existing evidence only. They do not enqueue jobs,
alter index state, rerun inference, or publish media.

```sh
python3 scripts/photos/rough-vision/count_saved_videos.py
python3 scripts/photos/rough-vision/query_video_example.py --exclude PREVIOUS_ASSET_UUID
python3 scripts/photos/rough-vision/query_video_example.py --asset VERIFIED_ASSET_UUID
python3 scripts/photos/rough-vision/inspect_saved_face_identity.py \
  --asset VERIFIED_ASSET_UUID --output /private/tmp/video-review/face-identities.json
python3 scripts/photos/rough-vision/inspect_saved_video_context.py \
  --asset VERIFIED_ASSET_UUID --output /private/tmp/video-review/context.json
python3 scripts/photos/rough-vision/render_saved_tracking.py \
  --asset VERIFIED_ASSET_UUID --output /private/tmp/video-review
```

The candidate query searches source-current whole-video descriptions for native
face records and existing action/tracking evidence. Its rank favors pose coverage; it is not
an accuracy score. The count command separates registered inventory, base index,
processing states, and distinct videos with current descriptions. The cricket
album is a separate scope. Missing descriptions do not mean missing videos.

`query_video_example.py --coverage` checks which evidence sets overlap.
`--kind specialist` reads saved cricket scene/chunk descriptions separately.
`--kind legacy --asset UUID` combines an existing path/size-matched whole-video
caption with already saved actor-window boundaries. It explicitly marks missing
chunk narratives rather than generating descriptions. The renderer accepts the
same mode as `--description-kind legacy`; these windows are not completed general
description chunks and the coverage denominator is the explicitly selected video.

The renderer requires Pillow. If ffmpeg is available, it also creates compact MP4
animations and verifies that each decodes. Output includes a local HTML review,
whole-video and individual chunk GIF/MP4 animations, exact saved chunk ranges,
descriptions, review caveats, an evidence export, and a JSON report. Private
outputs belong outside Git. Scripts and tests contain no private media or IDs.

The whole-video view and each chunk include overlapping saved ASR segments with
their original timestamps and verbatim text. `transcript.txt` contains the whole
saved transcript. Recognition errors remain unchanged; path/alias plus file-size
association is a hint, not verified audio identity or speaker attribution. A
segment crossing a chunk boundary is shown in full, with its original bounds.
Use `--offline --report-only` to update descriptions/transcripts from the local
export without rerendering animations or contacting the server.

Location appears in the review and animations when available. The face-identity
inspection also reads the original video's Immich GPS/place metadata by verified
asset ID. `inspect_saved_video_context.py` reads existing `photo_context` GPS
enrichment and legacy captions/ASR using path/alias and size association. Recorded
coordinates/place and model-derived GPS-context summaries are presented separately.
No lookup, landmark inference or new enrichment runs are started.

The general native adapter loads original-asset Immich GPS/place metadata, the
existing Immich metadata snapshot, completed GPS-based `photo_context` summaries,
and matching `photo_place_cache` nearby candidates. Legacy rows are matched by
path/alias and size and remain hints; original metadata is bound by verified asset
ID. Both whole-video and chunk prompts receive the context. Prompts require place
attribution and distinguish recorded location from model suggestions and nearby
landmarks that are not necessarily visible. Availability is explicit on missing
data or an Immich read failure. No new geocoding/provider calls are made.

Verify the exact checkout's adapter against one source-current video without
installing code, admitting work, or regenerating descriptions:

```sh
python3 scripts/photos/rough-vision/verify_video_location_context.py --asset VERIFIED_ASSET_UUID
python3 -m unittest discover -s scripts/photos/rough-vision -p test_general_location_context.py -v
```

The release installer includes the location loader. A code commit does not deploy
it or rewrite already prepared immutable packets or stored descriptions. Newly
admitted native packets use the adapter from the installed release. Reusing old
saved packets retains their original context.

Use `--offline` with the same asset and output directory to reproduce animations
from the saved local export. This does not recheck current server state. The
default command checks current source and provenance, then validates native
manifest/frame hashes, original timestamps, and display geometry. It requires a
unique current saved action/tracking result; it never creates missing tracks.

Body boxes and COCO pose joints use saved anonymous track IDs. Joints require a
saved confidence of at least 0.5; this is not calibrated accuracy. Cyan face boxes
are frame-local native detections. When `face-identities.json` exists in the output
directory (or is passed with `--face-links`), native person groups produce stable
Face 1, Face 2, etc. labels for the entire video, reused in all chunks. Face ID,
frame asset, pixel extent and box must match the saved evidence. Missing person
links show `Face ?`; body tracks never substitute for person identity.
No interpolation is performed between retained samples. GIF timing is
rounded to centiseconds, with a final 300 ms display hold. Every overlapping
chunk uses its stored start/end bounds and existing samples inside those bounds.
Descriptions are model suggestions. Older review annotations remain visible in
the report even when a newer scope description exists.

The read-only identity inspection compares saved PostgreSQL face records with
live Immich. Per-frame `face_id` identifies a detection; the nested API `person.id`
links detections to the same person. Saved null person links may be stale even
when detection was marked complete: the face-library dispatcher skips completed
coverage rather than refreshing later person assignments. Always inspect live
links before concluding that Immich recognition failed. This command refreshes
only the private local snapshot; it does not repair or mutate the index.

For an unassigned face, inspect detection completion, embedding count, person
groups and original keyframe visibility with the repeatable read-only diagnostic:

```sh
python3 scripts/photos/rough-vision/diagnose_video_faces.py --asset VERIFIED_ASSET_UUID
```

In Immich v3.4.2, `facesRecognizedAt` is set by face detection; it does not prove
person assignment. Archived keyframes can match an existing person but cannot
become core faces that create a new person group. The previous frame importer
uploaded keyframes as `archive`; the corrected importer uses `timeline`.
Do not substitute tracking IDs for missing person
groups or silently unarchive frames. The diagnostic reports API permission errors
explicitly; a 403 on administrative queue/config reads is not a failed face job.
Implementation reference: [Immich v3.4.2 person service](https://github.com/immich-app/immich/blob/v3.4.2/server/src/services/person.service.ts#L513-L596).

```sh
python3 -m unittest discover -s scripts/photos/rough-vision -p test_saved_tracking.py -v
```

## Authorized deployment and refresh (writes and model calls)

These commands require an explicit refresh/backfill request. They preserve prior
results and use the existing Daft execution and durable claim/provider receipts.
They reuse ingested frames, poses and transcripts; they do not extract media again.
Private plans and outputs must stay outside Git.

```sh
python3 scripts/photos/rough-vision/deploy_video_refresh.py \
  --plan PRIVATE_EXISTING_ADAPTER_PLAN --asset VERIFIED_ASSET_UUID \
  --request-id GPS_REFRESH_REVISION --output /private/tmp/video-refresh
python3 scripts/photos/rough-vision/check_video_refresh.py --deployment /private/tmp/video-refresh
```

The installer deploys an immutable server release and a dedicated Piglet Daft
worker. The asset allowlist and request ID freeze the refresh. Each chunk has its
own claim; the summary uses those exact completed children. `--resume` reuses the
same receipts and returns `already_complete` without inference after completion.
Unknown provider outcomes are held for review. Running unrelated library workers
are not hot-patched or restarted by this targeted deployment.

## Native face identities and eligibility

The face dashboard observer reads a typed PostgreSQL projection of native face
receipts. The receipt writer's transaction maintains the projection for new
rows and updates. To initialize it on an existing database, run
`python3 scripts/photos/rough-vision/install_face_observer_projection.py --apply`.
The initializer copies missing rows in bounded transactions and checks sampled
results against the original JSON query before marking the projection ready.
Use `--status` for progress, `--verify` to compare query results, and `--sizes`
to measure the original receipt JSON on those pages.

Refresh identity links on existing whole-video summaries and their saved chunks
with the identity backfill. It runs through the general Daft backfill queue and
publishes a new revision from the saved narrative, transcript, GPS context, and
source-bound Immich links. It creates zero new model requests. An original-video
assignment is video-level evidence. Retained-frame assignments follow their
source timestamps into the saved chunk boundaries.

```sh
python3 scripts/photos/rough-vision/audit_saved_video_identities.py \
  --manifest /private/tmp/video-identity-catch-up/manifest.json
python3 scripts/photos/rough-vision/deploy_identity_backfill.py \
  --manifest /private/tmp/video-identity-catch-up/manifest.json \
  --plan PRIVATE_EXISTING_ADAPTER_PLAN \
  --output /private/tmp/video-identity-catch-up/campaign --pilot 5
```

Reuse the same options with `--status --verify` to check pilot results and then
with `--apply --piglet-workers 2 --mac` to admit the full manifest. Use `--wait`
with the same paths to follow durable receipts until the queue drains. Keep the
manifest and worker receipts private. The same manifest has the same campaign
and job IDs. If a newer summary or source appeared after the audit, build a fresh
manifest to reconcile that source against its latest saved revision.

`Face 1` is a presentation label. `face_id` is Immich's actual per-detection UUID;
`person_id` is the real Immich person-group UUID linking detections across frames.
Neither is a body-track ID. New keyframes are uploaded with `timeline` visibility
so native recognition can create groups. This means analysis frames can appear in
the owner's timeline. Existing archived frames require explicit repair:

```sh
python3 scripts/photos/rough-vision/deploy_face_adapter.py --output /private/tmp/face-deployment.json
python3 scripts/photos/rough-vision/repair_video_face_identities.py \
  --asset VERIFIED_ASSET_UUID --output /private/tmp/face-repair
python3 scripts/photos/rough-vision/repair_video_face_identities.py \
  --asset VERIFIED_ASSET_UUID --output /private/tmp/face-repair --apply
python3 scripts/photos/rough-vision/repair_video_face_identities.py \
  --asset VERIFIED_ASSET_UUID --output /private/tmp/face-repair --sync-links
```

The importer deployment backs up the service unit, creates a new immutable code
revision, and preserves its stopped state; it refuses to interrupt a live worker.
The repair verifies source-current frame membership, ownership and generated frame
filenames, backs up visibility, updates only those keyframes, and submits native
recognition jobs for unassigned detections using stable job IDs. It never assigns
a person's identity itself or changes detection IDs. API work is bounded to 100
frames per transport call, with six concurrent reads inside each batch.

`--sync-links` appends verified associations to
`household_video_native_face_identity_history`; the
`household_video_native_face_identity_current` view supplies the current association
to new description packets. Original detection evidence/receipts remain intact.
Identical associations are no-ops; changes retain history. Missing person links
remain null. Unarchiving permits grouping but does not guarantee a match for every
face. Recognition still applies Immich's native thresholds.

## Daft backfill

```sh
python3 scripts/photos/rough-vision/plan_video_backfill.py --output /private/tmp/video-backfill-plan.json
python3 scripts/photos/rough-vision/deploy_video_backfill.py \
  --manifest /private/tmp/video-backfill-plan.json --plan PRIVATE_EXISTING_ADAPTER_PLAN \
  --output /private/tmp/video-backfill --workers 4
python3 scripts/photos/rough-vision/check_video_backfill.py --deployment /private/tmp/video-backfill
```

The read-only planner separates completed whole-video coverage, incomplete
chunk-only work, videos without general results, and archived-keyframe sources.
Only completed video candidates from the authorized manifest are considered for
description backfill. Daft checks existing GPS context first and skips sources
without useful location context. Read failures are errors, not missing-location
skips. Exact source/binding digests fence every refresh. Both chunk and whole-video
results retain previous revisions.

Daft async rows use a shared filesystem slot guard: `--workers` bounds actual
side effects across executor partitions, rather than relying only on a UDF's
per-partition concurrency. The run is detached in the existing signed-in Piglet
pod and stores its plan, per-video receipts and logs on the persistent volume.
It survives client disconnect; pod replacement requires `--resume` with the same
manifest/output. `needs_review` rows are not silently marked complete. After the
face stage, `--resume --reconcile-faces` can revisit face repairs without invoking
description work. A refresh of person links reads real Immich IDs into PostgreSQL;
it does not infer identities.

`--resume --reconcile-preflight` rechecks failed location reads that never started
description work, using the same Daft slot limit. It can resolve confirmed
missing-location rows; eligible sources remain flagged for a full resume. This
mode never invokes a model. Each completed run retains its own audit report.

Validation:

```sh
python3 -m pytest scripts/photos/rough-vision/test_video_refresh.py scripts/photos/rough-vision/test_general_location_context.py -q
DAFT_PYTHON scripts/photos/rough-vision/test_daft_backfill_slots.py
```

Use the existing Daft environment for `DAFT_PYTHON`. The concurrency test runs four
real Daft queries concurrently against the same four-slot guard, without network,
credentials or model calls. Repeatable readback commands verify live publication
and identity counts separately from unit tests.
