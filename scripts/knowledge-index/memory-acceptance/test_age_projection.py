"""Regression tests for the native face age projection and its correction boundaries."""

import json
import os
import runpy
import sqlite3
import sys
import tempfile
import time
import unittest
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

from report_age_tags import report
from update_age_tags import bind_births, fill


def identifier(number):
    return str(UUID(int=number))


OWNER, LIBRARY = identifier(1), identifier(2)
SUBJECT, OTHER = identifier(3), identifier(4)
PHOTO, FACE, PEER = identifier(5), identifier(6), identifier(7)
BOX = [0.1, 0.1, 0.2, 0.2]
CHECKSUM = "fixture-checksum"


class AgeProjectionTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.pilot = self.root / "pilot"
        self.album = self.pilot / "album-life-stage-pilot"
        self.album.mkdir(parents=True)
        self.births = {SUBJECT: 1978}
        self.registered = []
        self.captures = {
            PHOTO: {
                "date": "2005-07-13",
                "source": "corroborated camera and sidecar fixture",
                "semantic_kind": "capture",
                "reliability": "corroborated",
                "checksum": CHECKSUM,
            }
        }
        self.scope = [OWNER, LIBRARY]
        self.rows = [(FACE, PHOTO, SUBJECT, "Label", json.dumps(BOX))]
        self.disputed = {}
        self.owner_facts = {}
        self.composites = {}
        self.exact_subjects = []
        self.camera_history = []
        self.saved = sqlite3.connect(self.root / "library.sqlite3")
        self.addCleanup(self.saved.close)
        self.saved.executescript("""
            CREATE TABLE scope(owner,library);
            CREATE TABLE photos(id,day,checksum);
            CREATE TABLE jobs(asset,photo,status,input,outcome);
            CREATE TABLE reviewed(photo,card);
        """)
        self.saved.execute("INSERT INTO scope VALUES(?,?)", self.scope)
        self.saved.execute(
            "INSERT INTO photos VALUES(?,?,?)", (PHOTO, "2005-07-13", CHECKSUM)
        )
        self.saved.commit()

    def save_prediction(self, face=FACE, box=BOX, **values):
        self.saved.execute(
            "INSERT INTO jobs VALUES(?,?,?,?,?)",
            (face, PHOTO, "complete", json.dumps({"box": box}), json.dumps(values)),
        )
        self.saved.commit()

    def project(self, *, publish=False):
        files = {
            self.root / "age-birth-facts.json": {
                "scope": self.scope,
                "years": self.births,
            },
            self.root / "age-capture-evidence.json": self.captures,
            self.pilot / "scope.json": [OWNER, LIBRARY],
            self.pilot / "timeline-corroborated-age-evidence.json": {
                "assets": self.disputed
            },
            self.album / "owner-photo-facts.json": self.owner_facts,
            self.album / "composite-types.json": self.composites,
            self.album / "review-results.json": {"photos": []},
            self.album / "identity-descriptions.json": {"age": self.exact_subjects},
        }
        for path, fixture in files.items():
            path.write_text(json.dumps(fixture))
        db = sqlite3.connect(":memory:")
        try:
            db.executescript("""
                CREATE TABLE metadata(owner,library,observed);
                CREATE TABLE photos(asset PRIMARY KEY,checksum);
                CREATE TABLE faces(face PRIMARY KEY,photo,person,name,box);
            """)
            db.execute(
                "INSERT INTO metadata VALUES(?,?,?)", (OWNER, LIBRARY, time.time())
            )
            db.execute("INSERT INTO photos VALUES(?,?)", (PHOTO, CHECKSUM))
            if self.camera_history:
                for col in ("path", "make", "model"):
                    db.execute(f"ALTER TABLE photos ADD COLUMN {col} TEXT")
                db.execute(
                    "UPDATE photos SET path='Photos from 2000/IMG_0340.JPG',make='A',model='B'"
                )
                db.executemany(
                    "INSERT INTO photos VALUES(?,?,?,?,?)", self.camera_history
                )
            db.executemany("INSERT INTO faces VALUES(?,?,?,?,?)", self.rows)
            with (
                patch("socket.socket", side_effect=AssertionError("network")),
                patch("subprocess.Popen", side_effect=AssertionError("subprocess")),
            ):
                counts = fill(db, self.root, self.pilot, lambda sql: self.registered)
            if publish:
                db.commit()
                published = sqlite3.connect(self.root / "reader-identity.sqlite3")
                try:
                    db.backup(published)
                finally:
                    published.close()
            tags = {
                face: json.loads(detail)
                for face, detail in db.execute("SELECT face,detail FROM face_age_tags")
            }
            return tags, counts
        finally:
            db.close()

    def test_native_detection_without_job_adds_tag_without_inference(self):
        tags, counts = self.project(publish=True)
        self.assertEqual(tags[FACE]["effective_stage"], "adult")
        self.assertIsNone(tags[FACE]["visual_stage"])
        self.assertEqual(counts["scanned_faces"], 1)
        self.assertEqual(counts["changed_categories"], 1)
        self.assertEqual(counts["categories_added"], 1)
        self.assertEqual(counts["affected_photos"], 1)
        self.assertEqual(counts["inference_calls"], 0)
        again, replay_counts = self.project()
        self.assertEqual(tags, again)
        self.assertEqual(replay_counts["refresh_changes"], 0)

    def test_conflicting_visual_preserved_and_flagged_and_queryable(self):
        self.save_prediction(stage="young_adult", action="smiles")
        tags, counts = self.project()
        self.assertTrue(tags[FACE]["visual_disagreement"])
        self.assertEqual(tags[FACE]["visual_stage"], "young_adult")
        self.assertEqual(tags[FACE]["effective_stage"], "adult")
        self.assertEqual(counts["flagged_conflicts"], 1)
        self.assertEqual(counts["categories_reclassified"], 1)
        self.assertEqual(
            json.loads(self.saved.execute("SELECT outcome FROM jobs").fetchone()[0]),
            {"stage": "young_adult", "action": "smiles"},
        )

    def test_current_assignment_and_geometry_override_old_identity(self):
        self.save_prediction(stage="young_adult", box=[0.3, 0.3, 0.4, 0.4])
        tags, _ = self.project()
        self.assertIsNone(tags[FACE]["visual_stage"])
        self.rows[0] = (FACE, PHOTO, OTHER, "Renamed", json.dumps(BOX))
        tags, _ = self.project()
        self.assertIsNone(tags[FACE]["effective_stage"])

    def test_disputed_capture_and_source_checksum_fail_closed(self):
        self.disputed[PHOTO] = {"date_status": "owner disputed"}
        self.save_prediction(stage="young_adult")
        tag = self.project()[0][FACE]
        self.assertEqual(tag["status"], "conflict")
        self.assertIsNone(tag["effective_stage"])
        self.assertFalse(tag["visual_disagreement"])
        self.assertNotIn("visual_stage_disagrees_with_reliable_age", tag["reasons"])
        self.disputed.clear()
        self.captures[PHOTO]["checksum"] = "previous-version"
        tags, counts = self.project()
        self.assertIsNone(tags[FACE]["effective_stage"])
        self.assertEqual(counts["capture_assets_pending"], 1)
        self.captures[PHOTO] = {
            "reliability": "unknown",
            "reason": "deferred",
            "checksum": CHECKSUM,
        }
        self.assertEqual(self.project()[1]["capture_assets_pending"], 1)

    def test_confirmed_capture_preserves_disagreeing_machine_evidence(self):
        self.owner_facts[PHOTO] = {"confirmed_capture_date": "2010-02-03"}
        self.save_prediction(stage="adult")
        tags, counts = self.project()
        self.assertEqual(tags[FACE]["effective_stage"], "adult")
        self.assertTrue(tags[FACE]["capture_evidence_conflict"])
        self.assertEqual(counts["flagged_conflicts"], 1)
        self.assertEqual(
            tags[FACE]["provenance"]["other_capture_evidence"]["date"], "2005-07-13"
        )

    def test_camera_sequence_rejects_copied_clock_and_preserves_contrary_review(self):
        self.save_prediction(stage="young_adult")
        self.captures[PHOTO]["date"] = "2000-03-10"
        for i, date in [(21, "2002-03-04"), (38, "2003-04-16"), (347, "2000-03-12")]:
            asset = identifier(1000 + i)
            self.camera_history.append(
                (asset, CHECKSUM, f"Photos from {date[:4]}/IMG_{i:04d}.JPG", "A", "B")
            )
            self.captures[asset] = dict(self.captures[PHOTO], date=date)
            if i == 347:
                self.disputed[asset] = {"date_status": "owner disputed"}
            else:
                self.owner_facts[asset] = {"confirmed_capture_date": date}
        tag = self.project()[0][FACE]
        self.assertEqual(tag["status"], "conflict")
        self.assertIsNone(tag["effective_stage"])
        self.assertFalse(tag["visual_disagreement"])
        self.assertEqual(
            len(tag["provenance"]["camera_sequence_conflict"]["reviewed_anchors"]), 2
        )
        self.owner_facts[PHOTO] = {"confirmed_capture_date": "2006-03-10"}
        self.assertEqual(self.project()[0][FACE]["effective_stage"], "adult")

    def test_owner_and_registry_birth_conflict(self):
        self.registered = [(SUBJECT, 1980)]
        tags, counts = self.project()
        self.assertIsNone(tags[FACE]["effective_stage"])
        self.assertEqual(tags[FACE]["status"], "conflict")
        self.assertEqual(counts["flagged_conflicts"], 1)
        self.registered = [(SUBJECT, 1978), (SUBJECT, 1978)]
        self.assertEqual(self.project()[0][FACE]["effective_stage"], "adult")

    def test_depiction_withholds_only_the_depicted_face(self):
        self.births[OTHER] = 1979
        self.rows.append((PEER, PHOTO, OTHER, "Peer", json.dumps(BOX)))
        reviewed = {
            "media_type": "Photo",
            "faces": {"review-id": {"immich_face_id": PEER, "depicted_in": ["screen"]}},
        }
        self.saved.execute(
            "INSERT INTO reviewed VALUES(?,?)", (PHOTO, json.dumps(reviewed))
        )
        self.saved.commit()
        tags, _ = self.project()
        self.assertEqual(tags[FACE]["effective_stage"], "adult")
        self.assertEqual(tags[PEER]["status"], "composite")
        self.assertIsNone(tags[PEER]["effective_stage"])

    def test_reviewed_same_age_relationship_requires_current_pair(self):
        self.rows.append((PEER, PHOTO, OTHER, "", json.dumps(BOX)))
        original_tags, _ = self.project()
        tag = dict(
            original_tags[FACE],
            person_id=OTHER,
            source_checksum=CHECKSUM,
            profile="reviewed-photo-age-v1",
            age_turned=None,
            visual_stage="young_adult",
        )
        tag["provenance"] = dict(
            tag["provenance"],
            birth_year=None,
            reference_face=FACE,
            reference_person=SUBJECT,
            reference_birth_year=1978,
        )
        self.save_prediction(
            PEER, stage="adult", visual_stage="young_adult", age_tag=tag
        )
        tags, _ = self.project()
        self.assertEqual(tags[PEER]["effective_stage"], "adult")
        self.assertIsNone(tags[PEER]["provenance"]["birth_year"])
        self.assertEqual(tags[PEER]["visual_stage"], "young_adult")
        self.owner_facts[PHOTO] = {"confirmed_capture_date": "1998-07-13"}
        newer, _ = self.project()
        self.assertEqual(newer[FACE]["effective_stage"], "young_adult")
        self.assertEqual(newer[PEER]["effective_stage"], "young_adult")
        self.assertIsNone(newer[PEER]["provenance"]["birth_year"])
        self.births[SUBJECT] = 1960
        revised_birth, _ = self.project()
        self.assertEqual(revised_birth[PEER]["effective_stage"], "adult")
        self.assertIsNone(revised_birth[PEER]["provenance"]["birth_year"])
        self.assertEqual(
            revised_birth[PEER]["provenance"]["reference_birth_year"], 1960
        )
        reviewed = {
            "faces": {"ref": {"immich_face_id": FACE, "depicted_in": ["screen"]}}
        }
        self.saved.execute(
            "INSERT INTO reviewed VALUES(?,?)", (PHOTO, json.dumps(reviewed))
        )
        self.saved.commit()
        depicted, _ = self.project()
        self.assertIsNone(depicted[PEER]["effective_stage"])
        self.saved.execute("DELETE FROM reviewed")
        self.saved.commit()
        self.rows[0] = (FACE, PHOTO, identifier(99), "Reassigned", json.dumps(BOX))
        tags, _ = self.project()
        self.assertNotEqual(tags[PEER].get("profile"), "reviewed-photo-age-v1")
        self.assertNotEqual(tags[PEER]["status"], "derived")

    def test_exact_age_explicit_to_unique_current_subject_only(self):
        self.captures.clear()
        self.owner_facts[PHOTO] = {"age": 18, "confirmed_file_date": "2005-07-13"}
        self.exact_subjects = [
            {"asset": PHOTO, "subject": {"person_id": SUBJECT}, "owner": {"age": 18}}
        ]
        self.rows.append((PEER, PHOTO, OTHER, "Peer", json.dumps(BOX)))
        tags, _ = self.project()
        self.assertEqual(tags[FACE]["reviewed_age"], 18)
        self.assertEqual(tags[FACE]["effective_stage"], "young_adult")
        self.assertNotIn("reviewed_age", tags[PEER])
        self.assertIsNone(tags[PEER]["effective_stage"])
        self.disputed[PHOTO] = {"date_status": "owner disputed"}
        tags, counts = self.project()
        self.assertEqual(tags[FACE]["reviewed_age"], 18)
        self.assertTrue(tags[FACE]["other_age_evidence_conflict"])
        self.assertIsNone(tags[PEER]["effective_stage"])
        self.assertEqual(counts["flagged_conflicts"], 2)
        self.rows[1] = (PEER, PHOTO, SUBJECT, "Duplicate detection", json.dumps(BOX))
        tags, _ = self.project()
        self.assertFalse(any("reviewed_age" in tag for tag in tags.values()))

    def test_birth_binding_cli_resolves_once_and_rejects_invalid_or_ambiguous(self):
        self.project(publish=True)
        facts = self.root / "age-birth-facts.json"
        facts.unlink()
        script = Path(__file__).with_name("update_age_tags.py")
        mask = os.umask(0o077)
        try:
            with patch.object(
                sys, "argv", [str(script), str(self.root), "--birth", "Label=1969"]
            ):
                runpy.run_path(str(script), run_name="__main__")
        finally:
            os.umask(mask)
        self.assertEqual(
            json.loads(facts.read_text()),
            {"scope": self.scope, "years": {SUBJECT: 1969}},
        )
        bind_births(self.root, ["Label=1978"])
        self.assertEqual(json.loads(facts.read_text())["years"], {SUBJECT: 1978})
        with closing(sqlite3.connect(self.root / "reader-identity.sqlite3")) as db:
            for bad in ("Label=1800", "Missing=1970"):
                with (
                    self.subTest(bad=bad),
                    self.assertRaisesRegex(ValueError, "Unique current"),
                ):
                    bind_births(self.root, [bad])
            db.execute(
                "INSERT INTO faces VALUES(?,?,?,?,?)",
                (PEER, PHOTO, OTHER, "Label", json.dumps(BOX)),
            )
            db.commit()
            with self.assertRaisesRegex(ValueError, "Unique current"):
                bind_births(self.root, ["Label=1970"])
            self.assertEqual(json.loads(facts.read_text())["years"], {SUBJECT: 1978})
            facts.write_text(json.dumps({"scope": ["other", LIBRARY], "years": {}}))
            with self.assertRaisesRegex(ValueError, "scope"):
                bind_births(self.root, [])
            db.execute("UPDATE metadata SET observed=0")
            db.commit()
            with self.assertRaisesRegex(ValueError, "identities"):
                bind_births(self.root, [])

    def test_report_counts_effective_changes_estimates_and_direction(self):
        self.save_prediction(stage="young_adult")
        self.rows += [
            (PEER, PHOTO, OTHER, "Visual only", json.dumps(BOX)),
            (identifier(10), PHOTO, identifier(11), "Teen", json.dumps(BOX)),
            (identifier(12), PHOTO, identifier(13), "No prediction", json.dumps(BOX)),
            (identifier(14), PHOTO, SUBJECT, "Label", json.dumps(BOX)),
        ]
        self.save_prediction(PEER, stage="teen")
        self.save_prediction(identifier(10), stage="adult")
        self.save_prediction(identifier(14), stage="adult")
        self.registered = [(identifier(11), 1990), (identifier(13), 1980), (None, 1960)]
        _, counts = self.project(publish=True)
        view = report(self.root)
        self.assertEqual(view["changed_categories"], 3)
        self.assertEqual(view["affected_photos"], 1)
        self.assertEqual(view["categories_reclassified"], 2)
        self.assertEqual(view["categories_added"], 1)
        self.assertEqual(view["categories_withheld"], 0)
        self.assertEqual(view["flagged_conflicts"], 2)
        self.assertEqual(
            view["assigned_categories"], {"adult": 2, "teen": 1, "young_adult": 1}
        )
        self.assertEqual(view["effective_stages"]["teen"], 2)
        self.assertEqual(
            view["comparable_visual_estimates"],
            {"underestimated": 1, "overestimated": 1, "matched": 1},
        )
        self.assertEqual(view["faces"], counts["scanned_faces"])
        self.assertEqual(report(self.root, "lAbEl")["changed_categories"], 1)
        self.assertEqual(report(self.root, "nobody")["faces"], 0)
        script = Path(__file__).with_name("report_age_tags.py")
        output = StringIO()
        with (
            patch.object(
                sys,
                "argv",
                [str(script), "--root", str(self.root), "--person", "Label"],
            ),
            redirect_stdout(output),
        ):
            runpy.run_path(str(script), run_name="__main__")
        self.assertEqual(json.loads(output.getvalue()), report(self.root, "Label"))
        old_digest = view["output_sha256"]
        self.disputed[PHOTO] = {"date_status": "owner disputed"}
        _, revised = self.project(publish=True)
        self.assertGreater(revised["refresh_delta"]["categories_withheld"], 0)
        self.assertGreater(report(self.root)["categories_withheld"], 0)
        self.assertNotEqual(report(self.root)["output_sha256"], old_digest)

    def test_report_rejects_incomplete_and_stale_snapshot(self):
        self.project(publish=True)
        with closing(sqlite3.connect(self.root / "reader-identity.sqlite3")) as db:
            db.execute("DELETE FROM face_age_tags")
            db.commit()
            with self.assertRaisesRegex(ValueError, "do not cover"):
                report(self.root)
            db.execute("UPDATE metadata SET observed=0")
            db.commit()
        with self.assertRaisesRegex(ValueError, "Refresh"):
            report(self.root)

    def test_raw_scope_mismatch_and_legacy_snapshot(self):
        with closing(sqlite3.connect(self.root / "reader-identity.sqlite3")) as legacy:
            legacy.execute("CREATE TABLE metadata(owner,library,observed)")
        tags, counts = self.project()
        self.assertEqual(tags[FACE]["effective_stage"], "adult")
        self.assertEqual(counts["categories_added"], 1)
        self.saved.execute("UPDATE scope SET library=?", (identifier(999),))
        self.saved.commit()
        with self.assertRaisesRegex(ValueError, "Raw checkpoint scope"):
            self.project()

    def test_conflict_reason_source_version_and_corroborated_historical_source(self):
        self.captures[PHOTO]["version"] = "header-readback-v2"
        first, _ = self.project()
        self.assertEqual(
            first[FACE]["provenance"]["capture"]["evidence_ref"], "header-readback-v2"
        )
        historical = dict(
            first[FACE],
            profile="reviewed-photo-age-v1",
            source_checksum=CHECKSUM,
            person_id=SUBJECT,
        )
        self.save_prediction(
            stage="adult", visual_stage="young_adult", age_tag=historical
        )
        self.captures.clear()
        self.assertEqual(self.project()[0][FACE]["effective_stage"], "adult")
        self.captures[PHOTO] = {
            "checksum": CHECKSUM,
            "reliability": "conflict",
            "reason": "clock_disagreement",
        }
        conflicting, _ = self.project()
        self.assertEqual(conflicting[FACE]["status"], "conflict")
        self.assertIsNone(conflicting[FACE]["effective_stage"])
        self.assertIn("clock_disagreement", conflicting[FACE]["reasons"])

    def test_foreign_owner_birth_facts_rejected_before_publication(self):
        self.scope = [identifier(99), LIBRARY]
        with self.assertRaisesRegex(ValueError, "scope"):
            self.project()


if __name__ == "__main__":
    unittest.main()
