"""Reusable, source-bound HTML/MP4 exports of saved enrichment. No model work."""

from __future__ import annotations

import base64
import hashlib
from io import BytesIO
import json
import logging
from pathlib import Path
import shutil
from typing import Callable
from uuid import UUID
import zipfile

LOGGER = logging.getLogger(__name__)
MAX_CLIPS = 6
MAX_FRAMES = 300
MAX_MEDIA_BYTES = 100 * 1024 * 1024
ASSETS = Path(__file__).with_name("highlight_assets")
MediaReader = Callable[[dict], bytes]
SummaryReader = Callable[[str], list[dict]]


class HighlightError(ValueError):
    """An export cannot be made without changing or inventing evidence."""


def identifiers(values: list[str]) -> list[str]:
    """Require bounded, unique native video IDs, preserving selection order."""
    if not 1 <= len(values) <= MAX_CLIPS:
        raise HighlightError("select_one_to_six_videos")
    try:
        result = [str(UUID(value)) for value in values]
    except (ValueError, TypeError, AttributeError) as exc:
        raise HighlightError("invalid_video_id") from exc
    if len(set(result)) != len(result):
        raise HighlightError("duplicate_video_id")
    return result


def media_requests(item: dict, originals: bool = True) -> list[dict]:
    """Derive media solely from a source-current reader result, never HTTP paths."""
    requests = [{"kind": "frame", "path": frame["frame_path"],
                 "sha256": frame["frame_digest"]} for frame in item["native_frames"]]
    source = json.loads(item["source_version"])[0]
    if originals and source.startswith("/external/gphotos/"):
        relative = Path(source.removeprefix("/external/gphotos/"))
        if ".." in relative.parts:
            raise HighlightError("invalid_source_path")
        requests.append({"kind": "original", "path": str(Path("/local-3TB-backup/gphotos/library") / relative),
                         "sha256": item["source_sha256"]})
    return requests


def read_local_media(request: dict) -> bytes:
    """Read a bounded saved file inside the inventoried media roots."""
    path = Path(request["path"]).resolve(strict=True)
    roots = ([Path("/var/lib/household-video"),
              Path("/Users/kumagopa/Library/Application Support/photo-memory-acceptance")]
             if request["kind"] == "frame" else [Path("/local-3TB-backup/gphotos/library")])
    if not any(path.is_relative_to(root) for root in roots) or not path.is_file():
        raise HighlightError("media_path_outside_retained_roots")
    limit = (8 if request["kind"] == "frame" else 64) * 1024 * 1024
    if path.stat().st_size > limit:
        raise HighlightError("media_file_limit")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or hashlib.sha256(raw).hexdigest() != request["sha256"]:
        raise HighlightError("media_digest_mismatch")
    return raw


def overlay_people(item: dict) -> list[dict]:
    """Read named face geometry from current records, not a lossy people projection."""
    context = item.get('immich_saved_context', {})
    # Older local adapters carry only projected names. The Kubernetes reader
    # always supplies a status and authoritative original/keyframe records.
    if 'status' not in context:
        return item['people']['named_people']
    if context['status'] != 'available':
        raise HighlightError('current_face_records_required')
    links = {row['asset']: row for row in item['linked_keyframes']}
    expected = {item['asset'], *links}
    records = context.get('records', [])
    if (len(records) != len(expected) or {row['asset'] for row in records} != expected
            or context.get('requested_assets') != len(expected)
            or context.get('returned_assets') != len(expected)):
        raise HighlightError('incomplete_face_records')
    frames = {row['sample']: row for row in item['native_frames']}
    people = {}
    for record in records:
        link = links.get(record['asset'])
        if record.get('sample') != link:
            raise HighlightError('face_sample_binding_mismatch')
        if link and link['sample_id'] not in frames:
            raise HighlightError('face_sample_binding_mismatch')
        for face in record['faces']:
            if not face.get('name') or not face.get('person_id'):
                continue
            if link:
                extent = frames[link['sample_id']]['metadata']['geometry']['output']
                from .face_geometry import visible_box
                try:box=visible_box(face,extent)
                except ValueError as error:raise HighlightError(str(error)) from error
                if box!=face['box']:
                    face={**face,'box':box,'native_box':face['box'],'geometry_projection':'clipped_to_image_bounds'}
            person = people.setdefault(face['person_id'], {
                'person_id': face['person_id'], 'name': face['name'], 'evidence': []})
            person['evidence'].append({**face, 'asset': record['asset'],
                'sample_id': link['sample_id'] if link else None,
                'binding': 'source_current_immich_keyframe' if link else 'original_immich_asset'})
    return sorted(people.values(), key=lambda person: person['name'].casefold())


def normalize(item: dict, key: str, selection: dict, display_names: dict) -> dict:
    """Preserve exact sample geometry; names require exact linked keyframe faces."""
    if not item.get("completed_publications") or item.get("saved_preparation", {}).get("status") != "verified":
        raise HighlightError("completed_saved_preparation_required")
    if item.get('summary_publication',{}).get('status','current')!='current':
        raise HighlightError('current_saved_summary_publication_required')
    if any(child["status"] != "complete" for child in item["saved_result"].get("child_revisions", [])):
        raise HighlightError("incomplete_child_summary")
    panels = {p["sample"]["id"]: p["observations"] for p in item["saved_preparation"]["panels"]}
    people = overlay_people(item)
    frames = []
    for index, row in enumerate(sorted(item["native_frames"], key=lambda r: r["metadata"]["time"])):
        metadata = row["metadata"]
        if metadata.get("source_sha256") != item["source_sha256"] or metadata["sha256"] != row["frame_digest"]:
            raise HighlightError("sample_source_mismatch")
        extent = metadata["geometry"]["output"]
        observations = panels.get(row["sample"])
        if observations is None:
            observations = [o for o in item["native_observations"] if o["sample"] == row["sample"]]
        normalized = []
        for observation in observations:
            expected = {'sample_id': row['sample'], 'sample': row['sample'],
                        'source_sha256': item['source_sha256'], 'frame_sha256': row['frame_digest'],
                        'frame_digest': row['frame_digest'], 'geometry': metadata['geometry'],
                        'time': metadata['time'], 'asset': item['asset']}
            expected.update({k: metadata[k] for k in ('pts','time_base','origin_pts') if k in metadata})
            if any(k in observation and observation[k] != value for k,value in expected.items()):
                raise HighlightError('observation_source_mismatch')
            xy, scores, kind = observation.get("xy"), observation.get("scores"), "coco17"
            if not xy:
                landmarks = observation.get("landmarks")
                if isinstance(landmarks, str):
                    landmarks = json.loads(landmarks)
                if landmarks:
                    xy = [p[:2] for p in landmarks]
                    scores = [min(p[3:5]) for p in landmarks]
                    kind = "mediapipe33"
            if xy and (not scores or len(xy) != len(scores)):
                raise HighlightError("pose_geometry_mismatch")
            normalized.append({"track": observation["track"], "box": observation.get("box"),
                               "xy": xy, "scores": scores, "kind": kind})
        faces = []
        for person in people:
            for evidence in person["evidence"]:
                if (evidence.get("binding") == "source_current_immich_keyframe"
                        and evidence.get("sample_id") == row["sample"] and evidence.get("image_size") == extent):
                    faces.append({"name": display_names.get(person["name"], person["name"]),
                                  "saved_name": person["name"], "person_id": person["person_id"],
                                  "box": evidence["box"], "face_id": evidence["face_id"]})
        frames.append({"time": metadata["time"], "image": f"media/{key}-{index:03d}.jpg",
                       "width": extent[0], "height": extent[1], "observations": normalized,
                       "faces": faces, "sample": row["sample"], "sha256": row["frame_digest"]})
    if not frames:
        raise HighlightError("retained_frames_required")
    location = item["recorded_location"] or {}
    place = location.get("place", {})
    label = ", ".join(dict.fromkeys(place[k] for k in ("city", "state", "country") if place.get(k)))
    record = next((r for r in item.get("immich_saved_context", {}).get("records", []) if r["asset"] == item["asset"]), {})
    capture = record.get("capture_metadata", {})
    def saved_claim(claim: dict) -> dict | None:
        if (not claim or claim.get('value') in (None, 'unknown') or claim.get('binding_errors')
                or claim.get('usable_confidence') is None):
            return None
        return {k: claim.get(k) for k in ('value', 'evidence_frames', 'reason', 'uncertainty', 'usable_confidence')}
    def displayed_activity(scope: dict) -> dict | None:
        events=[e for e in scope.get('hand_interactions',[])
                if e.get('rubbing_label')=='likely_rubbing' and e.get('summary')
                and e.get('statue_rubbing_candidate') is True]
        if not events:return saved_claim(scope.get('activity',{}))
        return {'value':' '.join(dict.fromkeys(e['summary'] for e in events)),
                'evidence_frames':sorted({p['frame_index'] for e in events for p in e['motion_check']['evidence']}),
                'reason':'Saved indexer classification from visual contact and statue-relative hand movement.',
                'uncertainty':'Recall-oriented heuristic; pose or box jitter can produce false positives.',
                'usable_confidence':None,'basis':'saved_contact_and_measured_motion'}
    raw_scope = item.get('saved_result', {}).get('scope', {})
    scope = item.get('identity_resolved', raw_scope)
    context = item.get('saved_result', {}).get('shared', {}).get('context', {})
    user_context = context.get('user_context')
    if user_context and (user_context.get('asset') != item['asset']
                         or user_context.get('source_sha256') != item['source_sha256']
                         or user_context.get('provenance') != 'user_provided'):
        raise HighlightError('user_context_source_mismatch')
    return {"id": key, "asset": item["asset"], "title": selection.get("title") or place.get("city") or "A moment remembered.",
            "subtitle": selection.get("subtitle") or ", ".join(p["name"] for p in people) or "From your archive",
            "narrative": item["consolidated_summary"]["narrative"], "location": label,
            "face_backfill":item.get("face_backfill",{"status":"unknown"}),
            "audio": item['consolidated_summary'].get('audio',{'status':'no_saved_transcript','segments':[]}),
            "date": capture.get("dateTimeOriginal", ""), "timezone": capture.get("timeZone") or "UTC",
            "people": [display_names.get(p["name"], p["name"]) for p in people], "frames": frames,
            "original": None, "url": "https://immich.app.home.panderosystems.com/photos/" + item["asset"],
            "run": item["run"], "source_sha256": item["source_sha256"], "binding_digest": item["binding_digest"],
            "summary_receipt_sha256": item["summary_receipt_sha256"],
            "activity": displayed_activity(scope), "user_context": user_context,
            "named_actions":scope.get('narrative',{}).get('actor_actions',[]),
            "action_gaps":scope.get('narrative',{}).get('people_without_individually_bound_actions',[]),
            "visual_activity": saved_claim(raw_scope.get('activity', {})),
            "hand_interactions": scope.get('hand_interactions', []),
            "context_excerpt": user_context['statement'].split('. ', 1)[0].rstrip('.') + '.' if user_context else None,
            "tracking": item["saved_preparation"].get("tracking", {}).get("method", "unknown"),
            "chunks": [{"start": c["scope"]["start"], "end": c["scope"]["end"],
                        "description": c.get('identity_resolved',c['scope']).get('narrative',
                            c.get('identity_resolved',c['scope']).get('description',{})).get('value'),
                        "activity": displayed_activity(c.get('identity_resolved',c['scope']))} for c in item["clips"]],
            "poseFrames": sum(any(o["xy"] for o in f["observations"]) for f in frames)}


def prepare(spec: dict, root: Path, lookup: SummaryReader, read_media: MediaReader) -> dict:
    """Build private, inspectable inputs shared by the CLI and HTTP renderer."""
    from PIL import Image

    selections = spec["clips"]
    ids = identifiers([c["asset"] for c in selections])
    items = []
    for asset in ids:
        rows = lookup(asset)
        if len(rows) != 1 or rows[0]["asset"] != asset:
            raise HighlightError("one_source_current_video_required")
        items.append(rows[0])
    if sum(len(item["native_frames"]) for item in items) > MAX_FRAMES:
        raise HighlightError("retained_frame_limit")
    (root / "media").mkdir(parents=True, exist_ok=True, mode=0o700)
    total = 0
    clips = []
    for index, (item, selection) in enumerate(zip(items, selections, strict=True)):
        key = f"scene-{index+1}"
        clip = normalize(item, key, selection, spec.get("display_names", {}))
        requests = {r["sha256"]: r for r in media_requests(item, spec.get("originals", True))}
        for frame in clip["frames"]:
            raw = read_media(requests[frame["sha256"]])
            total += len(raw)
            if total > MAX_MEDIA_BYTES or hashlib.sha256(raw).hexdigest() != frame["sha256"]:
                raise HighlightError("media_limit_or_digest_mismatch")
            with Image.open(BytesIO(raw)) as image:
                if list(image.size) != [frame["width"], frame["height"]]:
                    raise HighlightError("frame_extent_mismatch")
            (root / frame["image"]).write_bytes(raw)
        original = next((r for r in requests.values() if r["kind"] == "original"), None)
        if original:
            raw = read_media(original)
            total += len(raw)
            if total > MAX_MEDIA_BYTES or hashlib.sha256(raw).hexdigest() != item["source_sha256"]:
                raise HighlightError("original_limit_or_digest_mismatch")
            clip["original"] = f"media/{key}-original.mp4"
            (root / clip["original"]).write_bytes(raw)
        clips.append(clip)
    data = {"clips": clips, "headline": spec.get("title", "Small moments. A bigger story."),
            "source": "Private saved-video summary service · API v1", "seconds_per_clip": 8,
            "policy": "Recorded samples are held between saved timestamps. No pose interpolation or inferred identities."}
    raw = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    (root / "data.js").write_text("window.SHOWCASE=" + raw + ";\n")
    for name in ("index.html", "app.js"):
        shutil.copyfile(ASSETS / name, root / name)
    return data


def package(root: Path, data: dict, video: bool) -> Path:
    """Make a single portable HTML file; treat stored descriptions only as text."""
    embedded = json.loads(json.dumps(data))
    def uri(path: str, mime: str) -> str:
        return "data:" + mime + ";base64," + base64.b64encode((root / path).read_bytes()).decode()
    for clip in embedded["clips"]:
        for frame in clip["frames"]:
            frame["image"] = uri(frame["image"], "image/jpeg")
        if clip["original"]:
            clip["original"] = uri(clip["original"], "video/mp4")
    page = (root / "index.html").read_text()
    page = page.replace('<script src="data.js"></script>', '<script>window.SHOWCASE=' + json.dumps(embedded, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c") + ';</script>')
    page = page.replace('<script src="app.js"></script>', '<script>' + (root / "app.js").read_text() + '</script>')
    if video:
        page = page.replace('href="highlight.mp4" download', 'href="' + uri("highlight.mp4", "video/mp4") + '" download="recall-highlight.mp4"')
    else:
        page = page.replace('<a href="highlight.mp4" download>Download the 24-second teaser ↓</a>', '<span>Original videos play inside this file</span>')
    target = root / "RECALL.html"
    target.write_text(page)
    (root / "README.txt").write_text("Open RECALL.html in a browser. It embeds all required media.\n" + data["policy"] + "\nNo source files, index rows, queues or identity records were changed.\n")
    return target


def render(spec: dict, root: Path, lookup: SummaryReader, read_media: MediaReader, format: str = "both") -> dict:
    """Single public entry point: saved IDs and adapters in, artifact paths out."""
    if format not in ("html", "mp4", "both"):
        raise HighlightError("unsupported_format")
    data = prepare(spec, root, lookup, read_media)
    outputs = {}
    if format in ("mp4", "both"):
        from .highlight_video import render as render_video
        render_video(root)
        outputs["mp4"] = str(root / "highlight.mp4")
    if format in ("html", "both"):
        outputs["html"] = str(package(root, data, format == "both"))
    receipt = {"schema_version": 1, "clips": [{k: c[k] for k in ("asset", "run", "source_sha256", "binding_digest", "summary_receipt_sha256")} for c in data["clips"]],
               "seconds": 8 * len(data["clips"]), "outputs": {k: {"sha256": hashlib.sha256(Path(v).read_bytes()).hexdigest(), "bytes": Path(v).stat().st_size} for k, v in outputs.items()}}
    (root / "receipt.json").write_text(json.dumps(receipt, indent=2))
    outputs["receipt"] = str(root / "receipt.json")
    return outputs
