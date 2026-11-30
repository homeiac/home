"""Read only previously authorized originals' date metadata on their storage host."""

import hashlib
import json
import os
import struct
import sys
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import duckdb
from PIL import Image, UnidentifiedImageError


def run(packet: dict) -> None:
    import pillow_heif

    base = Path(os.environ["PHOTO_LIBRARY"]).resolve()
    index = Path(os.environ["PHOTO_INDEX"]).resolve()
    wanted = packet["rows"]
    pillow_heif.register_heif_opener()
    stages = Counter()
    started = time.monotonic()

    @contextmanager
    def timed(stage):
        begin = time.monotonic()
        try:
            yield
        finally:
            stages[stage] += time.monotonic() - begin

    with (
        timed("catalog_read_seconds"),
        duckdb.connect(str(index / "knowledge.duckdb"), read_only=True) as db,
    ):
        db.execute("SET threads=1")
        db.execute("SET enable_progress_bar=false")
        catalog = {
            row[0]: row[1:]
            for row in db.execute(
                """SELECT path,size_bytes,taken_ts,sidecar_path
            FROM gphotos_media WHERE kind='media' AND path IN (SELECT unnest(?))""",
                [[row[1] for row in wanted]],
            ).fetchall()
        }
    reads = 0
    for asset, relative, checksum, prior in wanted:

        def emit(obj, asset=asset, checksum=checksum):
            print(json.dumps((asset, checksum, obj), separators=(",", ":")), flush=True)

        if relative not in catalog:
            emit({"reason": "not_catalogued"})
            continue
        size, taken, sidecar = catalog[relative]
        if taken is None or not sidecar:
            emit({"reason": "no_takeout_capture"})
            continue
        if (
            hashlib.sha1(("path:/external/gphotos/" + relative).encode()).hexdigest()
            != checksum
        ):
            emit({"reason": "source_mismatch"})
            continue
        try:
            photo, side = (base / relative).resolve(), (base / sidecar).resolve()
            if not photo.is_relative_to(base) or not side.is_relative_to(base):
                emit({"reason": "out_of_scope"})
                continue
            stat, ss = photo.stat(), side.stat()
            if stat.st_size != size or ss.st_size > 1024 * 1024:
                emit({"reason": "source_mismatch"})
                continue
            version = hashlib.sha256(
                json.dumps(
                    [
                        "host-header-v1",
                        checksum,
                        stat.st_ino,
                        size,
                        stat.st_mtime_ns,
                        sidecar,
                        ss.st_size,
                        ss.st_mtime_ns,
                        float(taken),
                    ]
                ).encode()
            ).hexdigest()
            if version == prior:
                emit({"reuse": version})
                continue
            if reads >= packet["limit"]:
                emit({"reason": "deferred"})
                continue
            if size > 128 * 1024 * 1024:
                emit({"version": version, "reason": "header_budget"})
                continue
            reads += 1
            # Never call image.getexif(): PNG can decode all pixels to find an
            # EXIF chunk after IDAT. Only consume bytes already exposed at open.
            with timed("header_open_and_parse_seconds"), photo.open("rb") as image_file:
                if hasattr(os, "posix_fadvise"):
                    os.posix_fadvise(image_file.fileno(), 0, 0, os.POSIX_FADV_RANDOM)
                with Image.open(image_file) as im:
                    raw_exif = im.info.get("exif")
                    clock = None
                    if isinstance(raw_exif, bytes) and len(raw_exif) <= 1024 * 1024:
                        tags = Image.Exif()
                        tags.load(raw_exif)
                        fields = tags.get_ifd(34665)
                        stamp = fields.get(36867)
                        if (tags.get(271) or tags.get(272)) and isinstance(stamp, str):
                            offset = fields.get(36881)
                            clock = {
                                "stamp": stamp.strip("\0"),
                                "offset": offset.strip("\0")
                                if isinstance(offset, str)
                                else None,
                            }
            if clock:
                with timed("read_and_parse_sidecar_seconds"):
                    current = json.loads(side.read_bytes())["photoTakenTime"][
                        "timestamp"
                    ]
                if int(current) != taken:
                    emit({"reason": "catalog_sidecar_mismatch"})
                    continue
            if (
                stat.st_mtime_ns != photo.stat().st_mtime_ns
                or ss.st_mtime_ns != side.stat().st_mtime_ns
            ):
                emit({"reason": "source_changed"})
                continue
            emit(
                {"version": version, "clock": clock, "taken": int(taken), "read": True}
            )
        except (UnidentifiedImageError, Image.DecompressionBombError):
            emit({"version": version, "reason": "unsupported_header"})
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            SyntaxError,
            ArithmeticError,
            IndexError,
            struct.error,
        ):
            emit({"reason": "header_unavailable"})

    print(
        json.dumps(
            {
                "stage_timings": dict(
                    stages, remote_total_seconds=time.monotonic() - started
                )
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    run(json.load(sys.stdin))
