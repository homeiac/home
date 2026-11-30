import unittest

from reader_geometry import checked_links


class TestPoseBinding(unittest.TestCase):
    def setUp(self):
        self.evidence = {
            "bodies": [
                {"observation_index": 0, "joints": [1]},
                {"observation_index": 1, "joints": [1]},
            ]
        }
        self.faces = {"face1": [0, 0, 1, 1]}
        self.review = {
            "payload_sha256": str(self.evidence),
            "face_boxes_sha256": str(self.faces),
            "links": [[0, "face1"]],
        }

    def test_binds_only_current_evidence(self):
        self.assertEqual(
            checked_links(self.review, self.evidence, self.faces, str), {0: "face1"}
        )
        self.assertEqual(checked_links(self.review, self.evidence, {}, str), {})
        self.assertEqual(
            checked_links(self.review, {"bodies": []}, self.faces, str), {}
        )
        self.assertEqual(checked_links({}, self.evidence, self.faces, str), {})

    def test_ambiguous_and_missing_endpoints(self):
        for pairs in ([[0, "face1"], [1, "face1"]], [[7, "face1"]], [[0, "gone"]]):
            with self.subTest(pairs=pairs):
                self.assertEqual(
                    checked_links(
                        dict(self.review, links=pairs), self.evidence, self.faces, str
                    ),
                    {},
                )


class TestProducerSelection(unittest.TestCase):
    def setUp(self):
        import hashlib
        import json
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import Mock, patch

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.digest = lambda obj: hashlib.sha256(
            json.dumps(obj, sort_keys=True).encode()
        ).hexdigest()
        self.store = Mock()
        self.store.get.return_value = None
        self.pkg = SimpleNamespace(
            store=SimpleNamespace(
                Store=Mock(return_value=self.store), digest=self.digest
            ),
            source=SimpleNamespace(Source=Mock()),
            remote_import=SimpleNamespace(
                strict_json=lambda data, limit: json.loads(data)
            ),
            compatibility=SimpleNamespace(select_compatible=Mock()),
        )
        self.faces = {"subject": [0, 0, 1, 1]}
        self.source = self.pkg.source.Source.return_value
        self.source.owner, self.source.library = "owner", "library"
        self.scope = (self.source.owner, self.source.library)
        self.source.current.return_value = {
            "scope": self.digest(list(self.scope)),
            "asset": "asset",
            "version": "checksum",
            "path": "p.jpg",
            "faces": self.faces,
        }
        self.payload = {
            "source_version": "checksum",
            "_evidence": {"key": "sample"},
            "transform": {"inference_wh": [100, 100]},
            "bodies": [
                {
                    "observation_index": 2,
                    "joints": [{"usable": True, "name": "nose", "x": 5, "y": 3}],
                }
            ],
        }
        self.selection = {
            "evidence": self.payload,
            "requested_profile": "base",
            "selected_profile": "linux",
            "compatibility_registry_sha256": "registry",
        }
        self.pkg.compatibility.select_compatible.return_value = self.selection
        raw = b'{"base_profile":"fixture","accepted_variants":["linux"]}'
        (self.root / "compatibility.json").write_bytes(raw)
        self.cfg = {
            "store": str(self.root),
            "profile": "base",
            "reviews": {},
            "compatibility": {
                "directory": "/fixture",
                "bundle_sha256": "pin",
                "registry_sha256": hashlib.sha256(raw).hexdigest(),
            },
        }
        from reader_geometry import open_compatibility

        self.load_bundle = open_compatibility
        patcher = patch("reader_geometry.open_compatibility", return_value=self.pkg)
        patcher.start()
        self.addCleanup(patcher.stop)

    def read(self, preview=False):
        from reader_geometry import load

        return load(
            self.cfg,
            self.root,
            self.scope,
            "asset",
            "checksum",
            "p.jpg",
            self.faces,
            preview=preview,
        )

    def test_accepted_variant_anonymous_until_exact_review(self):
        import copy

        self.store.read_input.return_value = b"\xff\xd8\xffsaved"
        anonymous, image = self.read(preview=True)
        self.assertEqual(
            (anonymous["requested_profile"], anonymous["selected_profile"]),
            ("base", "linux"),
        )
        self.assertEqual(image, self.store.read_input.return_value)
        self.assertIsNone(anonymous["bodies"][0]["face"])
        self.cfg["reviews"]["asset"] = {
            "payload_sha256": self.digest(self.payload),
            "face_boxes_sha256": self.digest(self.faces),
            "links": [[2, "subject"]],
        }
        self.assertEqual(self.read()[0]["bodies"][0]["face"], "subject")
        self.selection["evidence"] = dict(
            copy.deepcopy(self.payload), _evidence={"key": "replacement"}
        )
        self.assertIsNone(self.read()[0]["bodies"][0]["face"])
        self.selection["evidence"] = self.payload
        self.faces["subject"] = [0, 0, 0.7, 1]
        self.assertIsNone(self.read()[0]["bodies"][0]["face"])
        self.pkg.source.Source.return_value.read.assert_not_called()
        self.store.read_input.assert_called_once()

    def test_denied_registry_change_stale_source_and_revocation(self):
        self.pkg.compatibility.select_compatible.return_value = dict(
            self.selection, evidence=None
        )
        self.assertIsNone(self.read())
        self.pkg.compatibility.select_compatible.return_value = self.selection
        self.source.current.return_value["version"] = "new-content"
        self.assertIsNone(self.read())
        current = self.source.current.return_value
        self.source.current.return_value = None
        self.assertIsNone(self.read())
        current["version"] = "checksum"
        self.source.current.return_value = current
        (self.root / "compatibility.json").write_bytes(b"{}")
        self.pkg.compatibility.select_compatible.reset_mock()
        with self.assertLogs("reader_geometry", level="WARNING"):
            self.assertIsNone(self.read())
        self.pkg.compatibility.select_compatible.assert_not_called()
        self.store.get.return_value = self.payload
        self.assertEqual(self.read()[0]["selected_profile"], "base")

    def test_old_reader_configuration_stays_exact_only(self):
        from unittest.mock import patch

        self.cfg.pop("compatibility")
        self.cfg.update(adapter="old", adapter_sha256="oldhash")
        self.store.get.return_value = self.payload
        with patch(
            "reader_geometry.open_store", return_value=(self.store, self.digest)
        ):
            geometry, image = self.read()
        self.assertIsNone(image)
        self.assertEqual(geometry["selected_profile"], "base")
        self.store.get.assert_called_once_with(
            self.digest(list(self.scope)), "asset", "checksum", "base"
        )
        self.pkg.compatibility.select_compatible.assert_not_called()

    def test_loader_ignores_unpinned_sources_and_caches_verified_bytes(self):
        from reader_geometry import PARTS, bundle_sha

        files = {k: ("name = " + repr(k)).encode() for k in PARTS}
        files["compatibility"] = b"from .store import name as store_name"
        for name, raw in files.items():
            (self.root / (name + ".py")).write_bytes(raw)
        # Exercise the real function apart from this fixture's injected donor.
        import hashlib

        self.assertEqual(
            self.load_bundle(
                str(self.root), bundle_sha(files)
            ).compatibility.store_name,
            "store",
        )
        with self.assertRaisesRegex(ValueError, "changed"):
            self.load_bundle(str(self.root), hashlib.sha256(b"wrong").hexdigest())
