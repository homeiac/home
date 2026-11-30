"""Spatial captions follow current image geometry and stable roles, regardless of names."""

import unittest

from face_layout import single_row
from group_activity import PROFILE, project, source_key
from library_links import link_participants


class SpatialCaptions(unittest.TestCase):
    def setUp(self):
        self.boxes = {
            fid: [x, 0.30, x + 0.10, 0.42]
            for fid, x in [("third", 0.55), ("first", 0.13), ("middle", 0.34)]
        }

    def activity(self, boxes, names):
        ident = {
            fid: {"box": box, "name": names.get(fid)} for fid, box in boxes.items()
        }
        people = {
            fid: [{"action": "standing", "code": "ACT.001", "targets": []}]
            for fid in boxes
        }
        card = {"asset": "photo", "width": 100, "height": 100, "faces": {}}
        project(
            card,
            {
                "profile": PROFILE,
                "input_hash": source_key("photo", "c", boxes),
                "people": people,
            },
            "c",
            ident,
        )
        return card["group_activity"]["summary"], card

    def test_middle_role_and_both_sides_follow_mirrored_pixels_and_renames(self):
        for mirrored in [False, True]:
            boxes = {
                f: [1 - r, y, 1 - x, b] if mirrored else [x, y, r, b]
                for f, (x, y, r, b) in self.boxes.items()
            }
            names = {"first": "One", "third": "Three"}
            summary, card = self.activity(boxes, names)
            left, middle, right = single_row(boxes)
            self.assertEqual(
                summary,
                f"Unnamed person stands between {names[left]} and {names[right]}.",
            )
            relation = card["group_activity"]["sentences"][0]
            self.assertTrue(relation["group_context"])
            action = next(s for s in relation["spans"] if "verb" in s)

            native = {uid: face["face_id"] for uid, face in card["faces"].items()}

            self.assertEqual(native[action["roles"]["actor"]], middle)
            self.assertEqual(
                [(p["role"], native[p["face"]]) for p in action["participants"]],
                [("photo left", left), ("photo right", right)],
            )
            self.assertIn(
                "Renamed stands between",
                self.activity(boxes, dict(names, middle="Renamed"))[0],
            )

    def test_four_in_order_and_unclear_layouts(self):
        boxes = dict(self.boxes, fourth=[0.77, 0.30, 0.87, 0.42])
        self.assertEqual(
            self.activity(boxes, {k: k for k in boxes})[0],
            "From left to right in the photo, first, middle, third, and fourth stand.",
        )
        for moved in (
            [0.34, 0.6, 0.44, 0.72],
            [0.15, 0.30, 0.25, 0.42],
            [0.93, 0.30, 1, 0.42],
        ):
            with self.subTest(moved=moved):
                boxes = dict(self.boxes, middle=moved)
                self.assertEqual(single_row(boxes), [])
                self.assertNotIn("between", self.activity(boxes, {})[0])

    def test_plural_mentions_link_only_the_immediate_neighbour(self):
        for boxes, expected, prefix in [
            (self.boxes, ["middle"], " next to "),
            ({}, ["first", "middle"], " with "),
        ]:
            spans = [
                {"verb": "stands", "roles": {"actor": "third"}},
                {"text": " next to two people"},
            ]
            mention = {
                "words": "two people",
                "faces": [
                    {"face_id": f, "namespace": "immich"} for f in ["first", "middle"]
                ],
            }
            linked, missing = link_participants(
                spans, {"mentions": [mention]}, {k: k for k in self.boxes}, boxes=boxes
            )
            self.assertFalse(missing)
            self.assertEqual(linked[1]["text"], prefix)
            self.assertEqual([s["face"] for s in linked if "face" in s], expected)
            self.assertEqual([r["face"] for r in linked[0]["participants"]], expected)
