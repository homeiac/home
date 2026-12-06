# Enriched video summary acceptance

Complete means the lookup returns all saved, source-matched evidence from the
authorities below. An empty result is valid when the authority has no record.
An unavailable source must be reported as unavailable. The reader must never
extract media, call a model, enqueue work, or change saved results.

Run from the repository root with the existing Piglet connection.

```sh
python3 scripts/photos/rough-vision/accept-video-summary.py --cases PRIVATE_CASES.json
```

The command runs the actual `video-summary --json` lookup by filename and asset
ID, then checks it against separate PostgreSQL and Immich reads. It exits
nonzero when a section is missing, a record differs, or an authority cannot
be read. Output contains counts and failed checks. It leaves the private
narratives, transcripts, names and coordinates out of its report.
`passed` is the reader verdict. `indexing_passed` and each case's
`upstream_misses` report the separate indexing check.

## Required results

The same lookup must return one `consolidated_summary` with separate location,
faces, actions, and pose tracking sections. Each section reports availability
and points to the saved evidence in the same response.

**Indexing miss.** Rough indexing is expected to pass existing source-bound
Wikimedia GPS context to the indexer and preserve the cache key and candidates
in saved evidence. A lookup-time cache hit can recover the information for the
reader. It does not count as evidence that indexing received it. When the cache
record predates the publication and the saved input has no matching reference,
the executable reports an upstream miss separately from reader completeness.

| Section | Pass condition |
| --- | --- |
| Whole video | The exact asset, current source hash and binding, latest committed run, publication receipt, and original result match PostgreSQL. A lookup by UUID and filename returns the same record for the requested asset. |
| Clips | Each committed child appears once with its exact bounds, description, activities, actor and face evidence, and publication receipt. Clip membership matches the selected summary revision. The original result preserves failed or withheld child statuses when present. |
| Native frames and observations | `native_frames` and `native_observations` contain every row from the current native index for the asset, including timestamps, geometry, landmarks and tracks where saved. The verified preparation packet and its sampled pose evidence are separate. |
| Location, people and OCR | The original Immich asset provides recorded coordinates and place names. The lookup returns exact indexed keyframe and native face records, current identity references, and all readable original and keyframe OCR regions and visible Immich faces. Names are backed by Immich person and face IDs. A named face alone establishes no body-track or speaker identity. |
| Saved Immich and GPS enrichment | Preserve capture metadata, owner-scoped tags, and saved OCR for the exact original and retained keyframe assets. Return source-bound GPS enrichment inherited from previous results and any existing Wikimedia nearby-place cache entry for the recorded coordinates. Keep nearby candidates separate from the recorded location. Make no new Wikimedia call. |
| Transcript and prior context | Preserve all saved transcript segments with timestamps, text, and association information, plus linked prior captions, frames, tracks, face candidates and specialist context. Distinguish saved audio from a track association. |
| Actions and specialist detail | Return each current, source-matched action and specialist record alongside the generic result. Keep original evidence, review annotations and confidence fields available. |
| Coverage and origin | The catalog identifies completed library, GPS and identity publications. Return the saved results, receipts and linked contexts from matching backfill publications. A missing asset has no synthetic result. Include explicit availability for the Immich read, GPS cache and preparation packet. |

The private case file is a JSON array. Each entry contains `filename`, `asset`
and an optional `expect` object. Use `expect.profiles` for the expected completed
profile prefixes. To keep positive and negative cases in the sample, use
`expect.present` or `expect.absent` with any of `location`, `transcript`, `ocr`,
`named_people`, `native_actions`, `specialist`, or `wikimedia`. The executable checks exact
records independently of these coverage expectations. Cases and raw evidence
belong in a private directory.

Use a named-person case from each face-link path, a location-and-transcript
case, a completed identity-backfill case, and a case with missing optional
data. Include a case with nonempty specialist evidence when certifying that
path. Results apply to the cases exercised.

## Record misses for the next backfill

Run the acceptance query against the same private case file before and after a
round. Use a fresh output path each time to keep the earlier report for
comparison.

```sh
umask 077
python3 scripts/photos/rough-vision/accept-video-summary.py \
  --cases PRIVATE_CASES.json --misses PRIVATE_NEXT_ROUND_MISSES.json

jq -r '.misses[] | select(.upstream_misses | length > 0) |
  [.asset, .publication.run, (.upstream_misses | join(","))] | @tsv' \
  PRIVATE_NEXT_ROUND_MISSES.json
```

The miss report includes only asset IDs, publication bindings, and check codes.
It covers the supplied cases. Keep it private and rerun the query before using
an entry, since a newer publication or Immich assignment can resolve the miss.
Use `missing_current_publication` to identify assets without a current saved
summary. Use `reader_failures` to investigate lookup and evidence mismatches.
`wikimedia_context_not_passed_to_indexer` identifies a backfill candidate when
the matching cache entry existed before publication and the saved input lacks
it. The earlier six-case acceptance run found one miss of this kind even
though all six reader checks passed. A failed authority read exits with status
2 and yields no miss report.
An empty report after a successful run means the supplied cases had no misses.

For library-wide candidate selection, run the existing queries from the
backfill runtime checkout on `codex/backfill-fleet`. These commands use the
current source hash and binding. The GPS plan identifies each saved scope using
the older adapter and requires recorded-location preflight before a refresh.
Use the acceptance query for the exact Wikimedia cache-reference check,
including summaries that already record a location policy.
The identity audit compares current Immich person assignments on original
videos and retained frames against the latest saved whole-video
`native_face_links`. The retained-frame audit covers frame processing and
recognition independently of the summary links.

```sh
umask 077
python3 scripts/photos/rough-vision/plan_video_backfill.py \
  --output PRIVATE_NEXT_GPS_PLAN.json
python3 scripts/photos/rough-vision/audit_saved_video_identities.py \
  --manifest PRIVATE_NEXT_IDENTITY_PLAN.json
python3 scripts/photos/rough-vision/audit_video_face_coverage.py \
  --output PRIVATE_NEXT_FRAME_COVERAGE.json

jq -r '.description_candidates[] |
  select(.whole_video_saved and (.scopes_without_gps_adapter | length > 0)) |
  [.asset, (.scopes_without_gps_adapter | join(","))] | @tsv' \
  PRIVATE_NEXT_GPS_PLAN.json
```

Keep videos without a current whole-video summary in the initial-indexing
queue. Keep failed or unavailable authority reads pending investigation. For
the next acceptance run, retain representative missed cases and add examples
from newly discovered miss reasons.
