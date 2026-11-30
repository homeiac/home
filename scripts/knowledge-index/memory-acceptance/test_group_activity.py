import unittest

from group_activity import PROFILE, observe_scene, project, source_key, summarize
from PIL import Image


class GroupActions(unittest.TestCase):
    def test_applause_and_singer_plus_bystander(self):
        ids = ["a", "x", "y", "z", "zz"]
        boxes = {s: [0.1 * i, 0, 0.1 * i + 0.1, 0.2] for i, s in enumerate(ids)}
        reverse = dict(enumerate(ids[::-1], 6))
        forward = dict(enumerate(ids, 1))
        import json

        def model(_, prompt):
            wanted = json.loads(prompt.split("Requested labels: ")[1])
            labels = forward if min(wanted) < 6 else reverse
            return {
                "people": [
                    {
                        "label": n,
                        "actions": []
                        if labels[n] == "zz"
                        else [{"action": "singing", "preposition": "", "target": 0}]
                        if labels[n] == "a"
                        else [
                            {
                                "action": "clapping",
                                "preposition": "for",
                                "target": next(
                                    i for i, f in labels.items() if f == "a"
                                ),
                            }
                        ],
                    }
                    for n in wanted
                ]
            }

        people = observe_scene(Image.new("RGB", (120, 120)), boxes, model)
        names = {f: f.upper() for f in ids}
        self.assertEqual(summarize(people, names), "X, Y, and Z clap for A. A sings.")
        card = {
            "asset": "photo",
            "faces": {
                f: {"face_namespace": "immich", "face_id": f, "name": names[f]}
                for f in ids
            },
        }
        d = {
            "profile": PROFILE,
            "input_hash": source_key("photo", "sum", boxes),
            "people": people,
        }
        identity = {f: {"box": b} for f, b in boxes.items()}
        project(card, d, "new", identity)
        self.assertNotIn("group_activity", card)
        project(card, d, "sum", identity)
        obs = card["group_activity"]["observations"]
        self.assertEqual(len(obs), 5)
        self.assertEqual(
            next(
                s
                for row in obs
                if row["subject"] == "x"
                for s in row["spans"]
                if "verb" in s
            )["participants"],
            [{"role": "for", "face": "a"}],
        )
        self.assertEqual(obs[-1]["spans"][-1]["text"], " · action unclear")

    def test_two_recipients_and_multiple_actions_for_one_actor(self):
        people = {
            "a": [
                {
                    "action": "holding",
                    "code": "ACT.009",
                    "targets": [
                        {"preposition": "", "face": "b"},
                        {"preposition": "", "face": "c"},
                    ],
                },
                {"action": "smiling", "code": "ACT.005", "targets": []},
            ],
            "b": [],
            "c": [],
        }
        self.assertEqual(
            summarize(people, {k: k.upper() for k in people}),
            "A holds B and C. A smiles.",
        )

    def test_direction_disagreement_keeps_action_only(self):
        boxes = {"a": [0, 0, 0.2, 0.2], "b": [0.2, 0.2, 0.4, 0.4]}
        answers = iter(
            [
                [
                    {
                        "label": 1,
                        "actions": [
                            {"action": "clapping", "preposition": "for", "target": 2}
                        ],
                    },
                    {"label": 2, "actions": []},
                ],
                [
                    {"label": 3, "actions": []},
                    {
                        "label": 4,
                        "actions": [
                            {"action": "clapping", "preposition": "", "target": 0}
                        ],
                    },
                ],
            ]
        )
        result = observe_scene(
            Image.new("RGB", (48, 48)), boxes, lambda *_: {"people": next(answers)}
        )
        self.assertEqual(result["a"][0]["targets"], [])
        self.assertEqual(summarize(result, {"a": "A", "b": "B"}), "A claps.")

    def test_action_outside_starter_vocabulary_and_new_detection(self):
        boxes = {"f": [0, 0, 1, 1]}
        labels = iter((1, 2))

        def answer(*_):
            return {
                "people": [
                    {
                        "label": next(labels),
                        "actions": [
                            {"action": "rowing", "target": 0, "preposition": ""}
                        ],
                    }
                ]
            }

        people = observe_scene(Image.new("RGB", (24, 24)), boxes, answer)
        card = {"asset": "p", "faces": {}, "width": 12, "height": 18}
        result = {
            "profile": PROFILE,
            "input_hash": source_key("p", "s", boxes),
            "people": people,
        }
        project(card, result, "s", {"f": {"box": boxes["f"], "name": "X"}})
        self.assertEqual(card["group_activity"]["summary"], "X is rowing.")
        self.assertEqual(people["f"][0]["code"], "activity.en.rowing")
        self.assertEqual(next(iter(card["faces"].values()))["face_id"], "f")

    def test_reviewed_interaction_survives_unclear_model_and_stale_target_withholds_it(
        self,
    ):
        boxes = {"x": [0, 0, 0.2, 0.2], "y": [0.5, 0.5, 0.7, 0.7]}
        faces = {
            fid: {
                "face_namespace": "immich",
                "face_id": fid,
                "name": fid,
                "box": [10, 10, 20, 20] if fid == "x" else [60, 60, 20, 20],
            }
            for fid in boxes
        }
        spans = [
            {"face": "x"},
            {"text": " "},
            {
                "verb": "hugs",
                "code": "ACT.013",
                "id": "hug",
                "roles": {"actor": "x", "recipient": "y"},
            },
            {"text": " "},
            {"face": "y"},
            {"text": "."},
        ]
        review = {
            "width": 100,
            "height": 100,
            "faces": faces,
            "claims": [{"subject": "x", "spans": spans}],
        }
        decision = {
            "profile": PROFILE,
            "input_hash": source_key("asset", "s", boxes),
            "people": {"x": [], "y": []},
        }
        # The same source can enter the legacy and group views. Preserve other
        # rows even if their words happen to match a different person's caption.
        original = {
            "subject": "x",
            "spans": spans,
            "unresolved_participants": ["another person"],
        }
        card = {
            "asset": "asset",
            "faces": faces,
            "claims": [original],
            "individual": [{"subject": "y", "spans": spans}],
        }
        review["individual"] = [original]
        identity = {fid: {"box": box} for fid, box in boxes.items()}
        project(card, decision, "s", identity, review)
        self.assertEqual(card["group_activity"]["summary"], "x hugs y.")
        self.assertEqual(card["group_activity"]["reused_rows"], [0])
        self.assertEqual(
            card["group_activity"]["observations"][0]["unresolved_participants"],
            ["another person"],
        )
        self.assertEqual(card["group_activity"]["observations"][0]["spans"], spans)
        review["faces"]["y"]["box"] = [0, 0, 1, 1]
        project(card, decision, "s", identity, review)
        self.assertEqual(card["group_activity"]["summary"], "")
        self.assertEqual(card["group_activity"]["reused_rows"], [])

    def test_missing_person_does_not_complete(self):
        with self.assertRaisesRegex(ValueError, "Missing person"):
            observe_scene(
                Image.new("RGB", (24, 24)),
                {"f": [0, 0, 1, 1]},
                lambda *_: {"people": []},
            )
