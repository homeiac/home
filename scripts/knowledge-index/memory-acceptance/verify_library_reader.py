"""Verify authenticated served card/source links without printing reader credentials."""

import argparse
import json
import re
import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from library_links import validate_card
from PIL import Image


def verify(root: Path, assets: list[str], port: int = 19482) -> dict:
    base = f"http://127.0.0.1:{port}/"
    try:
        urlopen(base, timeout=10).close()
    except HTTPError as error:
        if error.code != 403:
            raise
    else:
        raise ValueError("Reader did not require authentication")
    key = (root / "reader.key").read_text()
    receipts = []
    for asset in assets:
        request = Request(
            base + "?asset=" + asset, headers={"Cookie": "library=" + key}
        )
        with urlopen(request, timeout=30) as response:
            html = response.read().decode()
            if response.headers.get("Cache-Control") != "no-store":
                raise ValueError("Private response must not be cached")
        cards = json.loads(
            re.search(
                r'<script id="scenes" type="application/json">(.*?)</script>',
                html,
                re.DOTALL,
            )[1]
        )
        if len(cards) != 1 or cards[0]["asset"] != asset:
            raise ValueError("Deep link did not select exactly the requested photo")
        card = cards[0]
        coverage = validate_card(card)
        if key in html:
            raise ValueError("Reader key leaked into served content")
        with urlopen(card["image"], timeout=30) as thumbnail:
            content = thumbnail.read(8_000_001)
        if len(content) > 8_000_000:
            raise ValueError("Oversize thumbnail")
        with Image.open(BytesIO(content)) as picture:
            picture.verify()
        with closing(
            sqlite3.connect(
                (root / "reader-identity.sqlite3").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            native = {
                fid: json.loads(box)
                for fid, box in db.execute(
                    "SELECT face,box FROM faces WHERE photo=?", (asset,)
                )
            }
        for face in card["faces"].values():
            fid = face.get("immich_face_id") or face["face_id"]
            if face["face_namespace"] != "immich" and not face.get("immich_face_id"):
                continue
            box = native[fid]
            cx, cy, w, h = face["box"]
            actual = [
                (cx - w / 2) / card["width"],
                (cy - h / 2) / card["height"],
                (cx + w / 2) / card["width"],
                (cy + h / 2) / card["height"],
            ]
            if any(abs(a - b) > 0.00001 for a, b in zip(actual, box)):
                raise ValueError("Rendered box differs from native detection")
        receipts.append(
            {
                "asset": asset,
                **coverage,
                "thumbnail_decodes": True,
                "native_geometry_matches": True,
            }
        )
    return {
        "authentication_required": True,
        "served_examples": receipts,
        "inference_calls": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--asset", action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.root, args.asset)
    args.output.write_text(json.dumps(result, indent=2))
    args.output.chmod(0o600)
    print(json.dumps(result))
