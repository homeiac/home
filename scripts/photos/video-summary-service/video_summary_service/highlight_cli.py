"""Generate local private highlights from the Kubernetes reader or saved exports."""

import argparse
import base64
import inspect
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import sys
import tempfile

from .highlights import HighlightError, identifiers, media_requests, read_local_media, render, MAX_MEDIA_BYTES


class KubernetesSummaryReader:
    """Read summaries from Kubernetes and source media from the inventoried storage host."""

    def __init__(self, summaries: Path | None = None):
        photos = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(photos / "server-migration"))
        from start_handoff import ssh
        self.ssh = ssh
        from .client import request
        self.request = request
        self.summaries = summaries
        self.cache = {}
        self.originals = True
        self.originals_only = False

    def lookup(self, asset: str) -> list[dict]:
        rows = (json.loads((self.summaries / (asset + ".json")).read_text()) if self.summaries
                else self.request("videos", video=asset))
        if len(rows) != 1:
            return rows
        requests = media_requests(rows[0], self.originals)
        if self.originals_only:
            requests = [r for r in requests if r['kind'] == 'original']
        code = ("import base64,json,hashlib,sys\nfrom pathlib import Path\n"
                "class HighlightError(ValueError): pass\n" + inspect.getsource(read_local_media) +
                "\nrequests=json.load(sys.stdin);result={};total=0\n"
                "for request in requests:\n raw=read_local_media(request);total+=len(raw)\n"
                " if total>100*1024*1024:raise HighlightError('media_limit')\n"
                " result[request['sha256']]=base64.b64encode(raw).decode()\n"
                "print(json.dumps(result))\n")
        result = subprocess.run(self.ssh("pumped-piglet") + [shlex.join(["/usr/bin/python3", "-c", code])],
                                input=json.dumps(requests), text=True, capture_output=True, timeout=120)
        if result.returncode:
            raise HighlightError("retained_media_read_failed: " + result.stderr[-500:])
        incoming = {key: base64.b64decode(value) for key, value in json.loads(result.stdout).items()}
        if sum(len(v) for v in self.cache.values()) + sum(len(v) for k,v in incoming.items() if k not in self.cache) > MAX_MEDIA_BYTES:
            raise HighlightError('media_limit')
        self.cache.update(incoming)
        return rows

    def media(self, request: dict) -> bytes:
        return self.cache[request["sha256"]]


def main() -> None:
    """Publish complete local artifacts only after the renderer succeeds."""
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--asset", action="append", help="Exact video UUID; repeat in playback order")
    choice.add_argument("--selection", type=Path, help="JSON: clips with asset/title/subtitle; optional display_names")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--format", choices=("html", "mp4", "both", "video-html"), default="both",
                        help="video-html plays original video with saved tracking overlays; no frame JPEGs")
    
    parser.add_argument("--summaries", type=Path, help="Use saved service exports named UUID.json (snapshot mode)")
    parser.add_argument("--no-originals", action="store_true", help="Export retained frames only")
    args = parser.parse_args()
    if args.format == 'video-html' and args.no_originals:
        parser.error('video-html requires the original video')
    os.umask(0o077)
    spec = json.loads(args.selection.read_text()) if args.selection else {"clips": [{"asset": a} for a in args.asset]}
    identifiers([c['asset'] for c in spec['clips']])
    spec["originals"] = not args.no_originals
    if args.output.exists():
        parser.error("Output already exists; select a new directory to preserve earlier artifacts.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    adapter = KubernetesSummaryReader(args.summaries)
    adapter.originals = spec["originals"]
    adapter.originals_only = args.format == 'video-html'
    lookup, media = adapter.lookup, adapter.media
    with tempfile.TemporaryDirectory(prefix=".recall-", dir=args.output.parent) as temporary:
        stage = Path(temporary) / "export"
        if args.format == 'video-html':
            from .video_overlay import render as render_overlay
            result = render_overlay(spec, stage, lookup, media)
        else:
            result = render(spec, stage, lookup, media, args.format)
        names = {key: Path(value).name for key, value in result.items()}
        stage.rename(args.output)
    print(json.dumps({key: str(args.output / name) for key, name in names.items()}))


if __name__ == "__main__":
    main()
