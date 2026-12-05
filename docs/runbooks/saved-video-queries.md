# Saved video queries and tracking animations

These commands use the existing inventory-based Piglet SSH transport and protected
PostgreSQL service. They read existing evidence only. They do not enqueue jobs,
alter index state, rerun inference, or publish media.

```sh
python3 scripts/photos/rough-vision/count_saved_videos.py
python3 scripts/photos/rough-vision/query_video_example.py
python3 scripts/photos/rough-vision/query_video_example.py --asset VERIFIED_ASSET_UUID
python3 scripts/photos/rough-vision/inspect_saved_face_identity.py \
  --asset VERIFIED_ASSET_UUID --output /private/tmp/video-review/face-identities.json
python3 scripts/photos/rough-vision/render_saved_tracking.py \
  --asset VERIFIED_ASSET_UUID --output /private/tmp/video-review
```

The candidate query searches source-current whole-video descriptions for saved
face links and actor evidence. Its rank favors existing pose coverage; it is not
an accuracy score. The count command separates registered inventory, base index,
processing states, and distinct videos with current descriptions. The cricket
album is a separate scope. Missing descriptions do not mean missing videos.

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

```sh
python3 -m unittest discover -s scripts/photos/rough-vision -p test_saved_tracking.py -v
```
