"""Source-bound saved routing and its zero-preview/model boundary."""

import json
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import group_queue
from action_evidence import plan_for_asset, plan_from_card
from group_activity import project
from group_activity_worker import process


class EvidenceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.asset = str(uuid4())
        self.main = self.root / "library.sqlite3"
        self.native = self.root / "reader-identity.sqlite3"
        with closing(sqlite3.connect(self.main)) as db, db:
            db.executescript("""CREATE TABLE scope(owner,library);INSERT INTO scope VALUES('o','l');
            CREATE TABLE photos(id,path,day,tags,checksum);
            CREATE TABLE reviewed(photo,card);
            CREATE TABLE jobs(asset,photo,person,name,input,status,outcome);""")
            db.execute(
                "INSERT INTO photos VALUES(?,'test.jpg','2020-01-01','{}','h')",
                (self.asset,),
            )
        with closing(sqlite3.connect(self.native)) as db, db:
            db.executescript("""CREATE TABLE metadata(owner,library,observed);CREATE TABLE photos(asset,checksum,path);
            CREATE TABLE faces(face,photo,name,person,box);CREATE TABLE photo_descriptions(asset,checksum,native_description,saved_summary,file_modified_at,size_bytes);""")
            db.execute("INSERT INTO photos VALUES(?,'h','test.jpg')", (self.asset,))
            db.execute("INSERT INTO metadata VALUES('o','l',?)", (time.time(),))
        self.face("a", "Alex", [0.1, 0.2, 0.3, 0.4])
        self.face("b", "Blair", [0.6, 0.2, 0.8, 0.4])

    def face(self, fid, name, box):
        with closing(sqlite3.connect(self.native)) as db, db:
            db.execute(
                "INSERT INTO faces VALUES(?,?,?,?,?)",
                (fid, self.asset, name, "p" + fid, json.dumps(box)),
            )

    def caption(self, text, summary="", stamp="first"):
        with closing(sqlite3.connect(self.native)) as db, db:
            db.execute("DELETE FROM photo_descriptions")
            db.execute(
                "INSERT INTO photo_descriptions VALUES(?,'h',?,?,?,123)",
                (self.asset, text, summary, stamp),
            )

    def plan(self):
        return plan_for_asset(self.root, self.asset)

    def run_cached(self):
        with (
            patch(
                "group_activity_worker.urlopen",
                side_effect=AssertionError("preview requested"),
            ),
            patch(
                "group_activity_worker.observe",
                side_effect=AssertionError("model called"),
            ),
        ):
            return process(self.root, self.asset, "test", "test", reuse_only=True)

    def outcome(self):
        return json.loads(
            (self.root / "reader-group-activity" / (self.asset + ".json")).read_text()
        )

    def test_reviewed_pose_consumer_preserves_exact_markers_and_withholds_anonymous_actions(self):
        cfg = {"profile": "base", "store": str(self.root), "reviews": {self.asset: {"links": []}}}
        config = self.root / "reader-geometry.json"
        config.write_text(json.dumps(cfg))
        points = {"left_wrist": [3, 0], "left_shoulder": [3, 2], "left_hip": [3, 4]}
        body = {"face": "a", "index": 0, "points": points}
        geometry = {"bodies": [body], "selected_profile": "base"}
        with patch("reader_geometry.load", return_value=(geometry, None)) as load:
            original = self.plan()
            self.assertIn("pose.wrist_above_shoulder", [x["code"] for x in original["claims"]["a"]])
            cfg["compatibility"] = {"bundle_sha256": "fixture", "registry_sha256": "fixture"}
            config.write_text(json.dumps(cfg))
            registry = self.root / "compatibility.json"
            registry.write_text("{}")
            self.assertEqual(original["dependency_marker"], self.plan()["dependency_marker"])
            geometry["selected_profile"] = "linux"
            variant = self.plan()
            self.assertNotEqual(original["dependency_marker"], variant["dependency_marker"])
            registry.write_text('{"denied":true}')
            body["face"] = None
            denied = self.plan()
            self.assertNotEqual(variant["dependency_marker"], denied["dependency_marker"])
            self.assertFalse(denied["claims"]["a"])
            self.assertIn("action", denied["missing"]["a"])
            cfg["reviews"] = {}
            config.write_text(json.dumps(cfg))
            load.reset_mock()
            self.assertFalse(self.plan()["claims"]["a"])
            load.assert_not_called()

    def test_existing_caption_typed_targets_negative_conflicts_and_source_recheck(self):
        self.caption("Alex hugs Blair. Blair holds a coffee cup.")
        plan = self.plan()
        self.assertFalse(plan["missing"])
        self.assertEqual(
            plan["people"]["a"][0]["targets"],
            [{"face": "b", "preposition": "", "role": "target"}],
        )
        self.assertFalse(plan["people"]["b"][0]["targets"])
        self.assertEqual(self.run_cached(), "saved")
        self.assertEqual(self.run_cached(), "reused")
        self.assertEqual(self.outcome()["backend"], "saved-evidence")
        self.assertEqual(self.outcome()["timing"]["model_request_seconds"], [])
        self.caption("Alex is not hugging Blair. Blair holds a coffee cup.")
        changed = self.plan()
        self.assertEqual(changed["blocked"], {"a": [["hugging", "b"]]})
        self.assertIn("a", changed["missing"])
        self.assertNotEqual(changed["evidence_hash"], plan["evidence_hash"])
        self.assertEqual(self.run_cached(), "needs_model")
        self.assertEqual(self.outcome()["evidence_hash"], plan["evidence_hash"])

    def test_ambiguous_actor_and_unknown_recipient_after_sufficient_solo_actions(self):
        self.caption("Alex smiles. Blair sits. A person is hugging another person.")
        self.assertEqual(self.plan()["missing"], {"a": ["hugging"], "b": ["hugging"]})
        self.assertEqual(self.run_cached(), "needs_model")
        self.face("c", "Alex", [0.4, 0.1, 0.5, 0.2])
        self.caption("Alex hugs Blair. Blair sits.")
        result = self.plan()
        self.assertFalse(result["people"]["a"])
        self.assertFalse(result["people"]["c"])

    def test_partial_observations_keep_all_boxes_and_fallback_narrows_subjects(self):
        from io import BytesIO

        from PIL import Image

        self.caption("Alex smiles. Blair is looking at a person.")
        seen = []

        def observe(_backend, _endpoint, _pictures, prompt, *args, **kw):
            wanted = json.loads(prompt.split("Requested labels: ")[1])
            seen.append(wanted)
            return {
                "people": [
                    {
                        "label": i,
                        "actions": [
                            {
                                "action": "looking",
                                "target": 1 if i == 2 else 4,
                                "preposition": "at",
                            }
                        ],
                    }
                    for i in wanted
                ]
            }

        jpeg = BytesIO()
        Image.new("RGB", (48, 48)).save(jpeg, format="JPEG")
        jpeg.seek(0)
        with (
            patch("group_activity_worker.urlopen", return_value=jpeg),
            patch("group_activity_worker.observe", side_effect=observe),
        ):
            self.assertEqual(process(self.root, self.asset, "test", "test"), "saved")
        self.assertEqual(seen, [[2], [3]])
        self.assertEqual(
            self.outcome()["model_people"]["b"][0]["targets"],
            [{"face": "a", "preposition": "at"}],
        )
        self.assertEqual(self.run_cached(), "reused")
        self.caption("Alex smiles. Blair is looking at a person.", stamp="new-file")
        self.assertEqual(self.run_cached(), "needs_model")

    def test_stale_marked_caption_rejected_and_model_free_due_work_woken(self):
        self.caption("Alex hugs Blair. Blair smiles.")
        group_queue.reconcile(self.root)
        self.assertEqual(self.run_cached(), "saved")
        rec = self.outcome()
        with closing(group_queue.connect(self.root)) as db, db:
            db.execute(
                "UPDATE jobs SET status='complete',outcome=? WHERE asset=?",
                (json.dumps(rec), self.asset),
            )
        group_queue.reconcile(self.root)
        with closing(group_queue.connect(self.root)) as db:
            self.assertEqual(
                db.execute(
                    "SELECT status FROM jobs WHERE asset=?", (self.asset,)
                ).fetchone()[0],
                "complete",
            )
        self.caption("Blair smiles.")
        with closing(sqlite3.connect(self.main)) as db, db:
            db.execute(
                "INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",
                (
                    "a",
                    self.asset,
                    "pa",
                    "Alex",
                    json.dumps(
                        {
                            "id": "a",
                            "photo": self.asset,
                            "path": "test.jpg",
                            "checksum": "stale",
                            "box": [0.1, 0.2, 0.3, 0.4],
                        }
                    ),
                    "complete",
                    json.dumps(
                        {"action": "stands", "verb": "stands", "code": "ACT.001"}
                    ),
                ),
            )
        group_queue.reconcile(self.root)
        with closing(group_queue.connect(self.root)) as db:
            self.assertEqual(
                db.execute(
                    "SELECT status FROM jobs WHERE asset=?", (self.asset,)
                ).fetchone()[0],
                "pending",
            )
        self.assertTrue(self.plan()["missing"]["a"])

    def test_reviewed_wrist_coverage_closes_only_generic_action(self):
        card = {"faces": {}}
        ident = {
            "a": {"name": "Alex", "box": [0, 0, 0.2, 0.2]},
            "b": {"name": "Blair", "box": [0.6, 0, 0.7, 0.2]},
        }
        pose = {
            "bodies": [
                {
                    "face": "a",
                    "points": {
                        "left_wrist": [3, 0],
                        "left_shoulder": [3, 2],
                        "left_hip": [3, 5],
                    },
                }
            ]
        }
        p = plan_from_card(card, ident, {}, "k", pose)
        self.assertNotIn("a", p["missing"])
        self.assertEqual(p["people"]["a"][0]["code"], "pose.wrist_above_shoulder")
        self.assertEqual(p["people"]["a"][0]["targets"], [])
        self.assertEqual(p["claims"]["a"][0]["source"], "reviewed_face_pose")
        p = plan_from_card(
            card,
            ident,
            {},
            "k",
            pose,
            {"native_description": "Alex is looking at another person."},
        )
        self.assertEqual(p["missing"]["a"], ["looking"])

    def test_object_and_new_target_preserve_distinct_group_claims(self):
        self.caption("Alex holds Blair. Blair smiles.")
        with closing(sqlite3.connect(self.main)) as db, db:
            db.execute(
                "INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",
                (
                    "a",
                    self.asset,
                    "pa",
                    "Alex",
                    json.dumps(
                        {
                            "id": "a",
                            "photo": self.asset,
                            "path": "test.jpg",
                            "checksum": "h",
                            "box": [0.1, 0.2, 0.3, 0.4],
                        }
                    ),
                    "complete",
                    json.dumps(
                        {
                            "action": "holds a coffee cup",
                            "verb": "holds",
                            "code": "ACT.009",
                        }
                    ),
                ),
            )
        self.assertEqual(self.run_cached(), "saved")
        d = self.outcome()
        faces = {
            "a": {
                "name": "Alex",
                "person_id": "pa",
                "face_id": "a",
                "face_namespace": "immich",
                "box": [20, 30, 20, 20],
            },
            "b": {
                "name": "Blair",
                "person_id": "pb",
                "face_id": "b",
                "face_namespace": "immich",
                "box": [70, 30, 20, 20],
            },
        }
        vals = {
            f: {"box": box, "name": faces[f]["name"]}
            for f, box in zip(faces, ([0.1, 0.2, 0.3, 0.4], [0.6, 0.2, 0.8, 0.4]))
        }
        spans = [
            {"face": "a"},
            {"text": " "},
            {"verb": "holds", "code": "ACT.009", "roles": {"actor": "a"}, "id": "x"},
            {"text": " a coffee cup."},
        ]
        card = {
            "asset": self.asset,
            "width": 100,
            "height": 100,
            "faces": faces,
            "claims": [{"subject": "a", "spans": spans}],
            "individual": [],
        }
        project(card, d, "h", vals)
        obs = card["group_activity"]["observations"]
        actor = next(x for x in obs if x["subject"] == "a")
        verbs = [x for x in actor["spans"] if "verb" in x]
        self.assertEqual(len(verbs), 2)
        self.assertEqual(verbs[-1]["participants"], [{"role": "target", "face": "b"}])


if __name__ == "__main__":
    unittest.main()
