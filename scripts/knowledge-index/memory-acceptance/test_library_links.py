"""Verify source-bound action links, renamed identities and exact photo navigation."""

import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from library_links import (
    action_spans,
    parts_spans,
    validate_card,
    link_participants,
    participant_key,
    unresolved_mentions,
)
from library_review import page, photo_card


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""CREATE TABLE photos(id TEXT,path TEXT,day TEXT,tags TEXT,region_count INT);
            CREATE TABLE reviewed(photo TEXT,card TEXT);
            CREATE TABLE jobs(asset TEXT,photo TEXT,person TEXT,name TEXT,input TEXT,status TEXT,outcome TEXT);""")
        self.photo = "00000000-0000-4000-8000-000000000001"
        self.row = (self.photo, "fixture.jpg", "2010-01-01", "{}", None)
        self.db.execute("INSERT INTO photos VALUES(?,?,?,?,?)", (*self.row[:4], 0))
        self.add("first", "Old name", [0.1, 0.2, 0.3, 0.4])
        self.add("second", "Other", [0.6, 0.2, 0.8, 0.4])

    def add(self, face, name, box, value=None):
        value = value or dict(
            stage="school_age",
            verb="stands",
            action="stands and smiles",
            code="ACT.001",
        )
        self.db.execute(
            "INSERT INTO jobs VALUES(?,?,?,?,?,?,?)",
            (
                face,
                self.photo,
                "person-" + face,
                name,
                json.dumps({"box": box}),
                "complete",
                json.dumps(value),
            ),
        )

    def test_each_actor_has_own_native_links_and_secondary_actions(self):
        card = photo_card(self.db, self.row)
        self.assertEqual(validate_card(card), {"faces": 2, "actions": 4})
        for item in card["individual"]:
            self.assertEqual(item["spans"][0]["face"], item["subject"])
            for span in item["spans"]:
                if "verb" in span:
                    self.assertEqual(span["roles"], {"actor": item["subject"]})

    def test_rename_uses_current_person_registry_without_rewriting_action(self):
        current = {
            "first": dict(
                person="new-cluster", name="New name", box=[0.1, 0.2, 0.3, 0.4]
            )
        }
        card = photo_card(self.db, self.row, current)
        self.assertEqual([f["name"] for f in card["faces"].values()], ["New name"])
        self.assertEqual(
            self.db.execute("SELECT name FROM jobs WHERE asset='first'").fetchone()[0],
            "Old name",
        )
        self.assertEqual(validate_card(card)["actions"], 2)

    def test_source_change_does_not_transfer_action_even_with_same_face_box(self):
        box = [0.1, 0.2, 0.3, 0.4]
        current = {"first": {"person": "p", "name": "Current", "box": box}}
        value = dict(id="first", photo=self.photo, path=self.row[1], checksum="current", box=box)
        for field in (None, "id", "photo", "path", "checksum"):
            with self.subTest(field=field):
                saved = value if field is None else {**value, field: "different"}
                self.db.execute("UPDATE jobs SET input=? WHERE asset='first'", (json.dumps(saved),))
                card = photo_card(self.db, self.row, current, checksum="current")
                self.assertEqual(validate_card(card)["actions"], 2 if field is None else 0)

    def test_geometry_change_does_not_reassign_saved_action(self):
        current = {
            "first": dict(
                person="new-cluster", name="New name", box=[0.5, 0.2, 0.7, 0.4]
            )
        }
        card = photo_card(self.db, self.row, current)
        self.assertEqual(validate_card(card)["actions"], 0)
        self.assertIn(
            "unavailable", next(iter(card["faces"].values()))["action_withheld"]
        )

    def test_reused_placeholders_do_not_all_turn_into_primary_actor(self):
        spans = parts_spans(
            self.photo,
            [
                dict(namespace="immich", face_id="first"),
                " holds ",
                dict(namespace="immich", face_id="second"),
                ".",
            ],
            {"first": "a", "second": "b"},
        )
        self.assertEqual([s["face"] for s in spans if "face" in s], ["a", "b"])
        self.assertEqual(next(s for s in spans if "verb" in s)["roles"], {"actor": "a"})

    def test_reused_descriptive_prefix_keeps_subject_and_links_copula_actions(self):
        spans = parts_spans(
            self.photo,
            [
                {"namespace": "immich", "face_id": "first"},
                " in a red shirt is sitting on a bed, looking directly at the camera.",
            ],
            {"first": "a"},
        )
        self.assertEqual(
            [s["verb"] for s in spans if "verb" in s], ["sitting", "looking"]
        )
        self.assertTrue(all(s["roles"] == {"actor": "a"} for s in spans if "verb" in s))

    def test_unverified_reference_is_not_resolved_by_elimination(self):
        self.assertEqual(
            unresolved_mentions(
                {
                    "action": "A young child sits on a bed",
                    "parts": [{"face_id": "first"}, " sits on a bed"],
                }
            ),
            [],
        )
        self.db.execute(
            "UPDATE jobs SET outcome=? WHERE asset='first'",
            (
                json.dumps(
                    dict(
                        stage="adult",
                        verb="stands",
                        action="stands beside another person",
                        code="ACT.001",
                    )
                ),
            ),
        )
        card = photo_card(self.db, self.row)
        self.assertIn(
            "another person", card["individual"][0]["unresolved_participants"]
        )
        self.assertEqual(
            [s for s in card["individual"][0]["spans"] if "face" in s],
            [{"face": card["individual"][0]["subject"]}],
        )

    def test_relative_clause_or_other_person_does_not_inherit_action(self):
        for text in (
            "stands beside a woman holding a cup",
            "stands beside a man who smiles",
            "stands beside another person and smiles",
            "stands beside a smiling woman",
            "stands beside a resting dog",
        ):
            spans = action_spans(
                self.photo, "first", {"action": text, "verb": "stands"}
            )
            self.assertEqual([s["verb"] for s in spans if "verb" in s], ["stands"])
        spans = action_spans(
            self.photo,
            "first",
            {"action": "stands smiling and looks up", "verb": "stands"},
        )
        self.assertEqual(
            [s["verb"] for s in spans if "verb" in s], ["stands", "smiling", "looks"]
        )

    def test_exact_photo_deep_link_ignores_default_ocr_filter(self):
        html = page(self.db, {"asset": [self.photo]})
        self.assertIn(self.photo, html)
        with self.assertRaises(ValueError):
            page(self.db, {"asset": ["not-a-uuid"]})

    def test_dangling_links_fail_before_delivery(self):
        card = photo_card(self.db, self.row)
        card["individual"][0]["spans"].append(
            {
                "verb": "looks",
                "id": "bad",
                "code": "ACT.008",
                "roles": {"actor": "missing"},
            }
        )
        with self.assertRaisesRegex(ValueError, "Dangling"):
            validate_card(card)

    def test_age_filter_matches_the_same_current_face_and_stage(self):
        self.db.executescript("""
            ALTER TABLE photos ADD COLUMN checksum DEFAULT 'v1';
            ATTACH DATABASE ':memory:' AS source;
            CREATE TABLE source.photos(asset, checksum);
            CREATE TABLE source.faces(face, photo, person, name, box);
            CREATE TABLE source.face_age_tags(face, status, stage, flagged, detail);
            INSERT INTO source.photos SELECT id, checksum FROM main.photos;
            INSERT INTO source.faces SELECT asset, photo, person, name, json_extract(input, '$.box') FROM jobs;
            INSERT INTO source.face_age_tags VALUES ('first','derived','adult',0,NULL),
                ('second','derived','young_adult',1,NULL);
        """)
        query = {"view": ["age-derived"], "q": ["Old name"], "stage": ["young_adult"]}
        self.assertIn("0 photos", page(self.db, query, current=True))
        query["stage"] = ["adult"]
        self.assertIn("1 photos", page(self.db, query, current=True))
        query["stage"] = ["invalid"]
        with self.assertRaisesRegex(ValueError, "Unknown life stage"):
            page(self.db, query, current=True)
        query = {"view": ["age-conflicts"], "q": ["Old name"]}
        self.assertIn("0 photos", page(self.db, query, current=True))

    def test_verified_reference_replaces_noun_and_adds_action_participant(self):
        spans = [
            {
                "verb": "stands",
                "id": "action",
                "code": "ACT.001",
                "roles": {"actor": "a"},
            },
            {"text": " beside another person"},
        ]
        decision = {
            "mentions": [
                {
                    "words": "another person",
                    "faces": [{"namespace": "immich", "face_id": "second"}],
                    "reason": "",
                }
            ]
        }
        linked, missing = link_participants(spans, decision, {"second": "b"})
        self.assertEqual(missing, [])
        self.assertEqual([s["face"] for s in linked if "face" in s], ["b"])
        self.assertEqual(linked[0]["roles"], {"actor": "a"})
        self.assertEqual(
            linked[0]["participants"], [{"face": "b", "role": "referenced person"}]
        )

    def test_companion_does_not_become_participant_of_unrelated_later_action(self):
        spans = [
            {
                "verb": "stands",
                "id": "stand",
                "code": "ACT.001",
                "roles": {"actor": "a"},
            },
            {"text": " beside another person, "},
            {
                "verb": "holding",
                "id": "hold",
                "code": "ACT.009",
                "roles": {"actor": "a"},
            },
            {"text": " a cup"},
        ]
        decision = {
            "mentions": [
                {
                    "words": "another person",
                    "faces": [{"namespace": "immich", "face_id": "second"}],
                    "reason": "",
                }
            ]
        }
        linked, _ = link_participants(spans, decision, {"second": "b"})
        self.assertEqual(
            linked[0]["participants"], [{"face": "b", "role": "referenced person"}]
        )
        holding = next(s for s in linked if s.get("id") == "hold")
        self.assertNotIn("participants", holding)

    def test_participant_key_binds_caption_pixels_and_geometry_not_names(self):
        identity = {"face": dict(name="Before", person="p", box=[0.1, 0.2, 0.3, 0.4])}
        initial = participant_key(
            "photo", "face", "stands beside a woman", "pixels", identity
        )
        identity["face"].update(name="After", person="new-cluster")
        self.assertEqual(
            initial,
            participant_key(
                "photo", "face", "stands beside a woman", "pixels", identity
            ),
        )
        self.assertNotEqual(
            initial,
            participant_key("photo", "face", "holds a woman", "pixels", identity),
        )
        self.assertNotEqual(
            initial,
            participant_key(
                "photo", "face", "stands beside a woman", "new pixels", identity
            ),
        )
        identity["face"]["box"][0] = 0.2
        self.assertNotEqual(
            initial,
            participant_key(
                "photo", "face", "stands beside a woman", "pixels", identity
            ),
        )


class QueueTests(unittest.TestCase):
    def test_bad_response_is_fenced_and_does_not_stop_later_photos(self):
        from link_library_participants import backfill

        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with sqlite3.connect(root / "library.sqlite3") as db:
                db.executescript(
                    "CREATE TABLE photos(id TEXT,checksum TEXT); CREATE TABLE jobs(asset TEXT,photo TEXT,input TEXT,outcome TEXT,status TEXT);"
                )
                for photo in ("a", "b"):
                    db.execute("INSERT INTO photos VALUES(?,?)", (photo, "pixels"))
                    db.execute(
                        "INSERT INTO jobs VALUES(?,?,?,?,?)",
                        (
                            photo,
                            photo,
                            "{}",
                            json.dumps(
                                {
                                    "verb": "stands",
                                    "action": "stands beside another person",
                                }
                            ),
                            "complete",
                        ),
                    )
            with sqlite3.connect(root / "reader-identity.sqlite3") as db:
                db.execute("CREATE TABLE photos(asset TEXT,checksum TEXT)")
                db.executemany(
                    "INSERT INTO photos VALUES(?,?)", [("a", "pixels"), ("b", "pixels")]
                )

            def fake(_root, photos):
                if photos == ["a"]:
                    raise ValueError("malformed model reply")
                return {"checked": 1}

            with patch("link_library_participants.run", side_effect=fake) as runner:
                first = backfill(root)
                self.assertTrue(first["finished"])
                self.assertEqual(first["failed_photos"], 1)
                self.assertEqual(runner.call_count, 2)
            with patch(
                "link_library_participants.run", return_value={"reused": 1}
            ) as runner:
                backfill(root)
                self.assertEqual(
                    [call.args[1] for call in runner.call_args_list], [["b"]]
                )


if __name__ == "__main__":
    unittest.main()
