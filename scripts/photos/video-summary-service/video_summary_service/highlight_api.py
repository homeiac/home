"""Optional private artifact endpoint using the same renderer as video-highlight."""

from dataclasses import dataclass
import os
from pathlib import Path
import tempfile
import threading
from urllib.parse import parse_qsl, urlsplit

from .highlights import HighlightError, identifiers, read_local_media
from .video_overlay import render

RENDER_SLOT = threading.BoundedSemaphore(1)


@dataclass(frozen=True)
class Artifact:
    """One downloadable private response; no public URL or durable server copy."""
    body: bytes
    mime: str
    filename: str


class BusyError(RuntimeError):
    """A bounded export is already running."""


def parse_request(target: str) -> tuple[list[str], str]:
    """Accept only native IDs and one documented output format."""
    url = urlsplit(target)
    pairs = parse_qsl(url.query, strict_parsing=True, max_num_fields=2, errors="strict")
    params = dict(pairs)
    if (url.path != "/v1/highlights" or url.scheme or url.netloc or url.fragment
            or len(pairs) != len(params) or set(params) != {"videos", "format"}
            or len(target) > 1024 or params["format"] != "html"):
        raise HighlightError("invalid_highlight_request")
    return identifiers(params["videos"].split(",")), params["format"]


def export(target: str, lookup) -> Artifact:
    """Render one bounded export in private temporary storage, then remove it."""
    assets, _ = parse_request(target)
    if os.environ.get("VIDEO_SUMMARY_ENABLE_HIGHLIGHTS") != "1":
        raise RuntimeError("highlights_not_enabled")
    if not RENDER_SLOT.acquire(blocking=False):
        raise BusyError("highlight_render_busy")
    try:
        with tempfile.TemporaryDirectory(prefix="video-highlight-") as temporary:
            root = Path(temporary)
            outputs = render({"clips": [{"asset": asset} for asset in assets]}, root, lookup, read_local_media)
            path = Path(outputs['html'])
            if path.stat().st_size > 160 * 1024 * 1024:
                raise HighlightError("artifact_size_limit")
            return Artifact(path.read_bytes(), "text/html; charset=utf-8", "RECALL.html")
    finally:
        RENDER_SLOT.release()
