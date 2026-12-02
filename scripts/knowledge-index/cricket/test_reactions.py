"""Reactions suggest possible outcomes only after cricket activity is visible."""

import unittest

from cricket.analyze import proposal
from cricket.reactions import outcome, supplement


class ReactionTests(unittest.TestCase):
    def test_reaction_language_and_counterexamples(self) -> None:
        for text, wanted in [
            ("four!", "four"),
            ("That is six!", "six"),
            ("four or six", "boundary_unclear"),
            ("run out", None),
            ("he's out!", None),
            ("bowled him", None),
            ("Attempted run out, but not out", "attempted_run_out"),
            ("failed run-out", "attempted_run_out"),
            ("run out attempt failed", "attempted_run_out"),
            ("attempted run out", None),
            ("not a failed run out", None),
            ("Was that a failed run out?", None),
            ("Howzat!", None),
            ("is he out?", None),
            ("go for six", None),
            ("not four", None),
            ("almost a six", None),
            ("great shot", None),
            ("need 6 runs", None),
        ]:
            with self.subTest(text=text):
                self.assertEqual(outcome(text), wanted)

    def test_missing_role_photos_and_mixed_roles_do_not_gain_audio_results(
        self,
    ) -> None:
        self.assertEqual(supplement([], {"kind": "video"}, {}, "a"), [])
        self.assertEqual(supplement([], {"kind": "photo"}, {}, "a"), [])
        items = [{"data": {"role": "batting"}}, {"data": {"role": "bowling"}}]
        self.assertEqual(supplement(items, {"kind": "video"}, {}, "a"), items)

    def test_possible_boundary_keeps_unanchored_actor_unknown_and_timed_evidence(
        self,
    ) -> None:
        asset = {"kind": "video", "duration": 50}
        window = {
            "start": 0,
            "end": 30,
            "audio": {
                "state": "speech",
                "segments": [{"start": 20, "end": 21, "text": "six!"}],
            },
        }
        role = proposal(
            {"role": "batting", "featured_batter": True}, asset, window, "a"
        )
        rows = supplement([role], asset, window, "a")
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[-1]["data"]["actor"])
        self.assertEqual(rows[-1]["evidence"]["identity_basis"], "unresolved")
        self.assertEqual(rows[-1]["data"]["outcome"], "six")
        self.assertEqual(rows[-1]["data"]["start"], 6)
        self.assertTrue(rows[-1]["evidence"]["timing_approximate"])
        self.assertEqual(rows[-1]["evidence"]["confidence"], "possible")
        self.assertEqual(supplement(rows, asset, window, "a"), rows)

    def test_only_unique_observed_episode_can_supply_actor(self) -> None:
        asset = {"kind": "video", "duration": 60}
        window = {
            "start": 0,
            "end": 30,
            "audio": {
                "state": "speech",
                "segments": [
                    {"start": 20, "end": 21, "text": "six!"},
                    {"start": 20, "end": 21, "text": "six!"},
                ],
            },
        }

        def episode(at: float, end: float, actor: str) -> dict:
            row = proposal(
                {
                    "role": "batting",
                    "featured_batter": True,
                    "runup_start": at,
                    "outcome_end": end,
                },
                asset,
                window,
                actor,
            )
            return row

        first, second = episode(2, 7, "other"), episode(16, 20, "adil")
        rows = supplement([first, second], asset, window, "adil")
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[-1]["data"]["actor"], "adil")
        self.assertEqual(rows[-1]["evidence"]["identity_basis"], "user_album_rule")
        self.assertIsNone(rows[-1]["data"]["delivery_start"])
        ambiguous = episode(17, 22, "other")
        self.assertIsNone(
            supplement([second, ambiguous], asset, window, "adil")[-1]["data"]["actor"]
        )
        second["evidence"]["tracking"]["scene_continuity"] = "cut"
        self.assertIsNone(
            supplement([second], asset, window, "adil")[-1]["data"]["actor"]
        )
        window["audio"]["segments"] = [{"start": 29, "end": 32, "text": "six!"}]
        self.assertEqual(supplement([first], asset, window, "adil"), [first])


if __name__ == "__main__":
    unittest.main()
