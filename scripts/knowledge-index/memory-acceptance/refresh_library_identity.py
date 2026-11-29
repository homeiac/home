"""Refresh a private, replaceable reader projection from authorized Immich metadata.

No inference, Immich mutations or operational checkpoint changes. The existing
owner-scoped inventory runs in a read-only MVCC transaction. Publish a new local
projection atomically so names and native face assignments can change independently
of saved observation text.
"""

import argparse
import json
import os
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from library_backfill import inventory


def refresh(root: Path, pilot: Path) -> dict:
    sys.path.insert(0, str(pilot / "reproduction"))
    from common import api_js, pg

    owner, library = json.loads((pilot / "scope.json").read_text())
    if api_js("console.log(JSON.stringify((await api('/users/me')).id))") != owner:
        raise ValueError("Immich owner changed")
    rows = inventory(owner, library, pg)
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
                CREATE TABLE photos(asset TEXT PRIMARY KEY,checksum TEXT);
                CREATE TABLE faces(face TEXT PRIMARY KEY,photo TEXT,person TEXT,name TEXT,box TEXT);
                CREATE INDEX face_photo ON faces(photo);""")
            db.execute(
                "INSERT INTO metadata VALUES(?,?,?)", (owner, library, time.time())
            )
            for asset, _path, _day, checksum, _ocr, _regions, faces in rows:
                db.execute("INSERT INTO photos VALUES(?,?)", (asset, checksum))
                db.executemany(
                    "INSERT INTO faces VALUES(?,?,?,?,?)",
                    [
                        (fid, asset, person, name, json.dumps(box))
                        for fid, person, name, box in faces
                    ],
                )
            count = db.execute("SELECT count(*) FROM faces").fetchone()[0]
        temporary.replace(root / "reader-identity.sqlite3")
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "photos": len(rows),
        "faces": count,
        "inference_calls": 0,
        "source_mutations": 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pilot", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(refresh(args.root, args.pilot)))
