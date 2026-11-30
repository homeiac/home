"""Refresh a private, replaceable reader projection from authorized Immich metadata.

No inference, Immich mutations or operational checkpoint changes. The existing
owner-scoped inventory runs in a read-only MVCC transaction. Publish a new local
projection atomically so names and native face assignments can change independently
of saved observation text.
"""

import argparse
import fcntl
import json
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from library_backfill import inventory
from review_openlabel import atomic_page
from update_age_tags import fill


def refresh(root: Path, pilot: Path, seal_backfill=False) -> dict:
    os.umask(0o077)
    with (root / "age-identity-refresh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _refresh(root, pilot, seal_backfill)


def _refresh(root: Path, pilot: Path, seal_backfill: bool) -> dict:
    sys.path.insert(0, str(pilot / "reproduction"))
    from common import api_js, pg

    owner, library = json.loads((pilot / "scope.json").read_text())
    if api_js("console.log(JSON.stringify((await api('/users/me')).id))") != owner:
        raise ValueError("Immich owner changed")
    rows = inventory(owner, library, pg, include_camera=True, include_descriptions=True)
    if not rows:
        raise ValueError("Empty scope; retaining previous projection")
    with closing(
        sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as saved:
        if saved.execute("SELECT owner,library FROM scope").fetchone() != (
            owner,
            library,
        ):
            raise ValueError("Reader and source scope differ")
    os.umask(0o077)
    handle, filename = tempfile.mkstemp(prefix=".reader-identity-", dir=root)
    os.close(handle)
    temporary = Path(filename)
    try:
        with closing(sqlite3.connect(temporary)) as db, db:
            db.executescript("""CREATE TABLE metadata(owner TEXT,library TEXT,observed REAL);
                CREATE TABLE photos(asset TEXT PRIMARY KEY,checksum TEXT,path TEXT,day TEXT,make TEXT,model TEXT);
                CREATE TABLE faces(face TEXT PRIMARY KEY,photo TEXT,person TEXT,name TEXT,box TEXT);
                CREATE INDEX face_photo ON faces(photo);
                CREATE TABLE photo_descriptions(asset TEXT PRIMARY KEY,checksum TEXT NOT NULL,
                    native_description TEXT,saved_summary TEXT,file_modified_at TEXT,size_bytes INTEGER);""")
            db.execute(
                "INSERT INTO metadata VALUES(?,?,?)", (owner, library, time.time())
            )
            for asset, path, day, checksum, _ocr, _regions, faces, make, model, description, summary, modified_at, size_bytes in rows:
                if not path.startswith("/external/gphotos/"):
                    raise ValueError("Unknown photo path mapping")
                db.execute(
                    "INSERT INTO photos VALUES(?,?,?,?,?,?)",
                    (
                        asset,
                        checksum,
                        path.removeprefix("/external/gphotos/"),
                        day,
                        make,
                        model,
                    ),
                )
                db.execute(
                    "INSERT INTO photo_descriptions VALUES(?,?,?,?,?,?)",
                    (asset, checksum, description, summary, modified_at, size_bytes)
                )
                db.executemany(
                    "INSERT INTO faces VALUES(?,?,?,?,?)",
                    [
                        (fid, asset, person, name, json.dumps(box))
                        for fid, person, name, box in faces
                    ],
                )
            stats = fill(db, root, pilot, pg)
            if seal_backfill and stats["capture_assets_pending"]:
                raise ValueError(
                    "Cannot seal before all current photos with faces have a capture-evidence disposition"
                )
            count = db.execute("SELECT count(*) FROM faces").fetchone()[0]
        temporary.replace(root / "reader-identity.sqlite3")
        atomic_page(
            root / "age-tag-progress.json",
            json.dumps({**stats, **stats["refresh_delta"]}),
        )
        if seal_backfill:
            receipt = root / "age-tag-backfill.json"
            if not receipt.exists():
                atomic_page(receipt, json.dumps(stats))
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "age_refresh_changes": stats["refresh_changes"],
        "photos": len(rows),
        "faces": count,
        "inference_calls": 0,
        "source_mutations": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument(
        "--seal-backfill",
        action="store_true",
        help="Save the first completed rollout counts",
    )
    args = parser.parse_args()
    print(json.dumps(refresh(args.root, args.pilot, args.seal_backfill)))
