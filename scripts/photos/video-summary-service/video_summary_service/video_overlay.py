"""Local original-video player using only source-bound saved tracking metadata."""

import base64
import hashlib
import json
from pathlib import Path

from .highlights import (ASSETS, MAX_FRAMES, MAX_MEDIA_BYTES, HighlightError,
                         MediaReader, SummaryReader, identifiers, media_requests, normalize)


def build_page(data: dict) -> str:
    """Combine a source-bound snapshot and original video with the current UI."""
    serialized = json.dumps(data, ensure_ascii=False, allow_nan=False).replace('<', '\\u003c')
    page = (ASSETS / 'video-overlay.html').read_text()
    page = page.replace('/*__OVERLAY_DATA__*/', 'window.SHOWCASE=' + serialized + ';')
    page = page.replace('/*__OVERLAY_GEOMETRY__*/', (ASSETS / 'overlay-geometry.js').read_text())
    return page.replace('/*__OVERLAY_PLAYER__*/', (ASSETS / 'video-overlay.js').read_text())


def render(spec: dict, root: Path, lookup: SummaryReader, read_media: MediaReader) -> dict:
    """Render portable HTML without fetching, decoding, or copying retained JPEGs.

    Summary and media adapters are injected so the same renderer can later be
    called by the service. No inference, identity resolution, or database writes.
    """
    selections = spec['clips']
    ids = identifiers([clip['asset'] for clip in selections])
    clips, receipts = [], []
    total = frame_count = 0
    for index, (asset, selection) in enumerate(zip(ids, selections, strict=True)):
        rows = lookup(asset)
        if len(rows) != 1 or rows[0]['asset'] != asset:
            raise HighlightError('one_source_current_video_required')
        item = rows[0]
        frame_count += len(item['native_frames'])
        if frame_count > MAX_FRAMES:
            raise HighlightError('retained_frame_limit')
        clip = normalize(item, f'scene-{index+1}', selection, spec.get('display_names', {}))
        geometries = {row['sample']: row['metadata']['geometry'] for row in item['native_frames']}
        for frame in clip['frames']:
            frame.pop('image')
            frame['geometry'] = geometries[frame['sample']]
        original = next((r for r in media_requests(item) if r['kind'] == 'original'), None)
        if original is None:
            raise HighlightError('verified_original_video_required')
        raw = read_media(original)
        total += len(raw)
        if len(raw) > 64 * 1024 * 1024 or total > MAX_MEDIA_BYTES:
            raise HighlightError('original_media_limit')
        if hashlib.sha256(raw).hexdigest() != item['source_sha256']:
            raise HighlightError('original_digest_mismatch')
        # Chrome rejects video/quicktime before decoding otherwise supported
        # MOV H.264/AAC tracks. Use its supported ISO-BMFF media type; preserve
        # the original verified bytes (no transcoding or timestamp changes).
        clip['original'] = 'data:video/mp4;base64,' + base64.b64encode(raw).decode('ascii')
        clips.append(clip)
        receipts.append({'asset': asset, 'run': clip['run'], 'source_sha256': clip['source_sha256'],
                         'binding_digest': clip['binding_digest'],
                         'summary_receipt_sha256': clip['summary_receipt_sha256'],
                         'saved_samples': len(clip['frames']), 'original_bytes': len(raw),
                         'frame_images_read': 0})
    data = {'clips': clips, 'headline': spec.get('title', 'Moments, in motion.'), 'max_sample_age': 0.5}
    # Metadata is JSON script data, never executable markup or innerHTML.
    page = build_page(data)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    output = root / 'highlight.html'
    output.write_text(page)
    receipt = root / 'receipt.json'
    receipt.write_text(json.dumps({'mode': 'original-video-with-saved-overlays', 'clips': receipts,
                                   'html_sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
                                   'max_sample_age_seconds': 0.5, 'inference_calls': 0}, indent=2))
    return {'html': str(output), 'receipt': str(receipt)}
