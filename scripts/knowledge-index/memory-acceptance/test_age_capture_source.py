"""Regression coverage for capture metadata acceptance and freshness boundaries."""

import json
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from age_capture_source import classify, collect, inventory


class CapturePolicy(unittest.TestCase):
    def setUp(self):
        self.original = {"stamp": "2005:07:13 14:07:42", "offset": None}

    def test_exact_sources_and_conflicts(self):
        takeout = 1121288862
        self.assertEqual(classify(self.original, takeout)["date"], "2005-07-13")
        self.assertEqual(
            classify(self.original, takeout - 86400 * 365)["reliability"], "conflict"
        )
        self.assertEqual(
            classify(self.original | {"offset": "-07:00"}, takeout)["reliability"],
            "corroborated",
        )
        self.assertEqual(
            classify(self.original | {"offset": "+01:00"}, takeout)["reliability"],
            "conflict",
        )
        for clock, stamp in [
            (None, takeout),
            (self.original, None),
            (self.original | {"stamp": "?"}, takeout),
            ({"stamp": "1700:01:01 00:00:00"}, takeout),
            (self.original | {"offset": "99"}, takeout),
        ]:
            self.assertEqual(classify(clock, stamp)["reliability"], "unknown")

    def test_new_year_requires_known_zone(self):
        taken = datetime(2020, 1, 1, 5, tzinfo=UTC).timestamp()
        clock = {"stamp": "2019:12:31 21:00:00"}
        self.assertEqual(classify(clock, taken)["reliability"], "conflict")
        self.assertEqual(
            classify(clock | {"offset": "-08:00"}, taken)["date"], "2019-12-31"
        )

    def test_reject_future_dates(self):
        self.assertEqual(
            classify({"stamp": "2999:01:01 00:00:00"}, 0)["reason"], "future_capture"
        )


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        with closing(sqlite3.connect(self.root / "library.sqlite3")) as db, db:
            db.executescript(
                "CREATE TABLE scope(owner,library); INSERT INTO scope VALUES('o','l'); "
                "CREATE TABLE photos(id,path,checksum); INSERT INTO photos VALUES('asset','p','hash');"
            )
        with closing(sqlite3.connect(self.root / "reader-identity.sqlite3")) as db, db:
            db.executescript(
                "CREATE TABLE metadata(owner,library,observed); CREATE TABLE photos(asset,checksum);"
                "CREATE TABLE faces(photo); INSERT INTO faces VALUES('asset'); "
                "INSERT INTO photos VALUES('asset','hash');"
            )
            db.execute("INSERT INTO metadata VALUES('o','l',?)", (time.time(),))
        self.target = self.root / "facts.json"

    def test_denied_removed_stale_and_replaced_sources(self):
        self.assertEqual(inventory(self.root), [("asset", "p", "hash")])
        with closing(sqlite3.connect(self.root / "reader-identity.sqlite3")) as db, db:
            db.execute("update photos set checksum='changed'")
        self.assertEqual(inventory(self.root), [])
        with closing(sqlite3.connect(self.root / "reader-identity.sqlite3")) as db, db:
            db.execute("update metadata set observed=0")
        with self.assertRaisesRegex(ValueError, "Stale"):
            inventory(self.root)

    def test_current_photos_need_no_legacy_job(self):
        with closing(sqlite3.connect(self.root / "reader-identity.sqlite3")) as db, db:
            db.execute("ALTER TABLE photos ADD COLUMN path text")
            db.execute("UPDATE photos SET path='existing'")
            db.execute("INSERT INTO photos VALUES('new','new-checksum','new-path')")
            db.execute("INSERT INTO faces VALUES('new')")
        self.assertEqual(
            inventory(self.root),
            [("asset", "existing", "hash"), ("new", "new-path", "new-checksum")],
        )

    def run_records(self, records, **kwargs):
        executable = self.root / "ssh"
        executable.write_text(
            "#!/usr/bin/env python3\nimport sys\nsys.stdin.read()\nprint("
            + repr("\n".join(map(json.dumps, records)))
            + ")\n"
        )
        executable.chmod(0o700)
        with patch.dict(
            os.environ, PATH=str(self.root) + os.pathsep + os.environ["PATH"]
        ):
            return collect(self.root, 1, self.target, **kwargs)

    def test_reuse_and_mismatched_response_not_published(self):
        good = [
            "asset",
            "hash",
            {
                "clock": {"stamp": "2005:07:13 14:07:42"},
                "taken": 1121288862,
                "version": "v",
            },
        ]
        self.assertEqual(self.run_records([good])["corroborated"], 1)
        first = self.target.read_bytes()
        self.assertEqual(
            self.run_records([["asset", "hash", {"reuse": "v"}]])["reused"], 1
        )
        self.assertEqual(self.target.read_bytes(), first)
        with self.assertRaisesRegex(ValueError, "binding"):
            self.run_records([["wrong", "hash", {"reuse": "v"}]])
        self.assertEqual(self.target.read_bytes(), first)
        self.assertEqual(
            self.run_records([["asset", "hash", {"reason": "source_changed"}]])[
                "unknown"
            ],
            1,
        )

    def test_limits(self):
        with self.assertRaises(ValueError):
            collect(self.root, 0, self.target)
        with (
            patch("subprocess.Popen", side_effect=AssertionError("probe not allowed")),
            self.assertRaises(ValueError),
        ):
            collect(self.root, 1, self.root / "age-capture-evidence.json", sample=3)

    def test_interrupted_and_resumed_checkpoint_is_atomic(self):
        import contextlib
        import io
        from unittest.mock import MagicMock

        self.target = self.root / "age-capture-evidence.json"
        items = [(str(i), str(i) + ".jpg", "hash") for i in range(1001)]
        reasons = [
            [asset, "hash", {"reason": "deferred", "version": str(i)}]
            for i, (asset, _, _) in enumerate(items)
        ]
        with (
            patch("age_capture_source.inventory", return_value=items),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            first = self.run_records(
                [*reasons, {"stage_timings": {"catalog_read_seconds": 0.05}}],
                host="fixture",
            )
            self.assertEqual(first["pending"], 1001)
            self.assertEqual(
                json.loads((self.root / "age-capture-progress.json").read_text()), first
            )
            self.assertEqual(first["stage_timings"]["catalog_read_seconds"], 0.05)
            second = self.run_records(reasons)
            self.assertEqual(first["snapshot_sha256"], second["snapshot_sha256"])
        self.target = self.root / "sample.json"
        (self.root / "age-capture-host.txt").write_text("fixture")
        self.run_records([["asset", "hash", {"reason": "test"}]], sample=1)
        with self.assertRaisesRegex(ValueError, "Invalid storage host"):
            collect(self.root, 1, self.target, host="-InvalidHost")
        with self.assertRaisesRegex(ValueError, "Cached capture"):
            self.run_records([["asset", "hash", {"reuse": "wrong"}]])
        with self.assertRaisesRegex(ValueError, "Unexpected capture telemetry"):
            self.run_records([{"unexpected": 0}])
        for body, code, exc in [
            ("invalid line\n", 0, ValueError),
            ("", 124, RuntimeError),
        ]:
            with self.subTest(stderr_exit=code):
                child = MagicMock()
                child.stdout = io.StringIO(body)
                child.poll.return_value = None
                child.wait.return_value = code
                with (
                    patch("subprocess.Popen", return_value=child),
                    self.assertRaises(exc),
                ):
                    collect(self.root, 1, self.target)
                child.kill.assert_called_once()

    def test_command_line_collects_through_scoped_fixture(self):
        import contextlib
        import io
        import runpy
        import sys

        empty = self.root / "ssh"
        empty.write_text(
            "#!/usr/bin/env python3\nimport sys,json\nsys.stdin.read()\nprint(json.dumps(['asset','hash',{'reason':'fixture'}]))\n"
        )
        empty.chmod(0o700)
        program = Path(__file__).with_name("age_capture_source.py")
        output = io.StringIO()
        original_umask = os.umask(0o077)
        try:
            with (
                patch.dict(
                    os.environ, PATH=str(self.root) + os.pathsep + os.environ["PATH"]
                ),
                patch.object(
                    sys,
                    "argv",
                    [
                        str(program),
                        str(self.root),
                        "--sample",
                        "1",
                        "--output",
                        str(self.target),
                    ],
                ),
                contextlib.redirect_stdout(output),
            ):
                runpy.run_path(str(program), run_name="__main__")
        finally:
            os.umask(original_umask)
        self.assertEqual(json.loads(output.getvalue())["processed"], 1)


class StorageReader(unittest.TestCase):
    def test_original_tag_sidecar_and_no_png_decode(self):
        import contextlib
        import hashlib
        import io
        from unittest.mock import Mock

        import duckdb
        from PIL import Image, PngImagePlugin

        from age_capture_host import run

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            ims = root / "photos"
            ims.mkdir()
            side = ims / "side.json"
            side.write_text(json.dumps({"photoTakenTime": {"timestamp": "1121288862"}}))
            jpeg = ims / "a.jpg"
            exif = Image.Exif()
            exif[271] = "camera"
            exif[34665] = {36867: "2005:07:13 14:07:42", 36881: "-07:00"}
            with Image.new("RGB", (16, 16)) as im:
                im.save(jpeg, exif=exif)
                im.save(ims / "b.png")
            with duckdb.connect(str(root / "knowledge.duckdb")) as db:
                db.execute(
                    "CREATE TABLE gphotos_media(path text,size_bytes bigint,taken_ts bigint,sidecar_path text,kind text)"
                )
                for name in ("a.jpg", "b.png"):
                    db.execute(
                        "INSERT INTO gphotos_media VALUES(?,?,?,?,?)",
                        (
                            name,
                            (ims / name).stat().st_size,
                            1121288862,
                            "side.json",
                            "media",
                        ),
                    )
            rows = [
                [
                    str(i),
                    n,
                    hashlib.sha1(("path:/external/gphotos/" + n).encode()).hexdigest(),
                    None,
                ]
                for i, n in enumerate(("a.jpg", "b.png"))
            ]

            def inspect(rows):
                result = io.StringIO()
                with (
                    patch.dict(
                        os.environ, PHOTO_LIBRARY=str(ims), PHOTO_INDEX=str(root)
                    ),
                    patch.dict("sys.modules", pillow_heif=Mock()),
                    patch.object(
                        PngImagePlugin.PngImageFile,
                        "load",
                        side_effect=AssertionError("PNG decode"),
                    ),
                    contextlib.redirect_stdout(result),
                ):
                    run({"rows": rows, "limit": 10})
                return [
                    json.loads(line)[2]
                    for line in result.getvalue().splitlines()
                    if line.startswith("[")
                ]

            a, b = inspect(rows)
            self.assertEqual(
                a["clock"], {"stamp": "2005:07:13 14:07:42", "offset": "-07:00"}
            )
            self.assertIsNone(b["clock"])
            reused = inspect(
                [row[:3] + [rec["version"]] for row, rec in zip(rows, (a, b))]
            )
            self.assertEqual(reused, [{"reuse": a["version"]}, {"reuse": b["version"]}])
            side.write_text('{"photoTakenTime":{"timestamp":"1"}}')
            changed = inspect(
                [row[:3] + [rec["version"]] for row, rec in zip(rows, (a, b))]
            )
            self.assertEqual(changed[0], {"reason": "catalog_sidecar_mismatch"})

    def test_scope_quota_source_races_and_recovery(self):
        import contextlib
        import hashlib
        import io
        import runpy
        import sys
        from unittest.mock import Mock

        import duckdb
        from PIL import Image

        from age_capture_host import run

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            photos = root / "photos"
            photos.mkdir()
            side = photos / "side"
            side.write_text('{"photoTakenTime":{"timestamp":"1121288862"}}')
            (photos / "bad.jpg").write_bytes(b"bad")
            with (photos / "huge.tiff").open("wb") as f:
                f.truncate(129 * 1024 * 1024)
            with Image.new("RGB", (4, 4)) as im:
                tags = Image.Exif()
                tags[271] = "camera"
                im.save(photos / "no-date.jpg", exif=tags)

            def checksum(path):
                return hashlib.sha1(
                    ("path:/external/gphotos/" + path).encode()
                ).hexdigest()

            sets = {
                "no-side.jpg": (1, None, None),
                "bad-binding.jpg": (1, 1, "side"),
                "escape.jpg": (1, 1, "../elsewhere"),
                "absent.jpg": (1, 1, "side"),
                "bad-size.jpg": (10, 1, "side"),
                "huge.tiff": ((photos / "huge.tiff").stat().st_size, 1, "side"),
                "bad.jpg": (3, 1, "side"),
                "no-date.jpg": (
                    (photos / "no-date.jpg").stat().st_size,
                    1121288862,
                    "side",
                ),
            }
            (photos / "bad-size.jpg").write_bytes(b"a")
            with duckdb.connect(str(root / "knowledge.duckdb")) as db:
                db.execute(
                    "CREATE TABLE gphotos_media(path text,size_bytes bigint,taken_ts bigint,sidecar_path text,kind text)"
                )
                db.executemany(
                    "INSERT INTO gphotos_media VALUES(?,?,?,?,'media')",
                    [[k, *v] for k, v in sets.items()],
                )

            def probe(names, limit=20, cli=False):
                rows = [
                    [n, n, ("wrong" if n == "bad-binding.jpg" else checksum(n)), None]
                    for n in names
                ]
                packet = {"rows": rows, "limit": limit}
                buf = io.StringIO()
                with (
                    patch.dict(
                        os.environ, PHOTO_LIBRARY=str(photos), PHOTO_INDEX=str(root)
                    ),
                    patch.dict("sys.modules", pillow_heif=Mock()),
                    contextlib.redirect_stdout(buf),
                ):
                    if cli:
                        with patch.object(
                            sys, "stdin", io.StringIO(json.dumps(packet))
                        ):
                            runpy.run_path(
                                str(Path(__file__).with_name("age_capture_host.py")),
                                run_name="__main__",
                            )
                    else:
                        run(packet)
                return {
                    a: r
                    for a, _, r in [
                        json.loads(x)
                        for x in buf.getvalue().splitlines()
                        if x.startswith("[")
                    ]
                }

            with (
                patch.object(os, "posix_fadvise", create=True) as advisory,
                patch.object(os, "POSIX_FADV_RANDOM", 1, create=True),
            ):
                results = probe(["not-in-catalog.jpg", *sets], cli=True)
            advisory.assert_called()
            self.assertEqual(results["no-date.jpg"]["clock"], None)
            self.assertEqual(
                {a: r["reason"] for a, r in results.items() if "reason" in r},
                {
                    "not-in-catalog.jpg": "not_catalogued",
                    "no-side.jpg": "no_takeout_capture",
                    "bad-binding.jpg": "source_mismatch",
                    "escape.jpg": "out_of_scope",
                    "absent.jpg": "header_unavailable",
                    "bad-size.jpg": "source_mismatch",
                    "huge.tiff": "header_budget",
                    "bad.jpg": "unsupported_header",
                },
            )
            self.assertEqual(
                probe(["no-date.jpg"], limit=0)["no-date.jpg"]["reason"], "deferred"
            )
            image_open = Image.open

            def changed(*args, **kwargs):
                image = image_open(*args, **kwargs)
                st = side.stat()
                os.utime(side, ns=(st.st_atime_ns, st.st_mtime_ns + 100_000_000))
                return image

            with patch.object(Image, "open", side_effect=changed):
                self.assertEqual(
                    probe(["no-date.jpg"])["no-date.jpg"]["reason"], "source_changed"
                )
