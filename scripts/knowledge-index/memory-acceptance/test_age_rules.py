"""Verify source age rules without private identities, I/O, inference or dates guessed."""

import json
import unittest

from age_rules import AGE_MAP, derive_age, stage_for_age


class AgeRulesTests(unittest.TestCase):
    def fact(self, value="2016-08-01", **changes):
        return dict(
            semantic_kind="capture", reliability="confirmed", date=value, **changes
        )

    def test_approved_map_boundaries(self):
        for lower, upper, stage in AGE_MAP:
            with self.subTest(stage=stage):
                self.assertEqual(stage_for_age(lower), stage)
                if upper is not None:
                    self.assertEqual(stage_for_age(upper), stage)
        self.assertEqual(stage_for_age(25), "young_adult")
        self.assertEqual(stage_for_age(26), "adult")
        for value in (-1, True, 1.5, "26", None):
            with self.subTest(invalid=value), self.assertRaises(ValueError):
                stage_for_age(value)

    def test_reliable_age_wins_without_rewriting_visual_observation(self):
        fact = self.fact(source="user-confirmed capture", revision=3)
        result = derive_age("young_adult", 1978, fact, "2016-08-01")
        self.assertEqual(result["effective_stage"], "adult")
        self.assertEqual(result["age_turned"], 38)
        self.assertEqual(result["visual_stage"], "young_adult")
        self.assertTrue(result["visual_disagreement"])
        self.assertEqual(result["status"], "derived")
        self.assertEqual(result["provenance"]["capture"]["revision"], 3)
        self.assertNotIn("capture_year", fact)

    def test_calendar_year_not_exact_birthday_age(self):
        for day in ("2016-01-01", "2016-12-31", "2016"):
            result = derive_age("adult", 1978, self.fact(day))
            self.assertEqual(result["age_turned"], 38)
            self.assertIn("calendar year", result["provenance"]["age_convention"])
        self.assertNotIn("exact_age", result)

    def test_corroborated_year_only(self):
        result = derive_age(
            "young_adult",
            2000,
            {
                "semantic_kind": "capture",
                "reliability": "corroborated",
                "year": 2026,
            },
        )
        self.assertEqual(
            (result["age_turned"], result["effective_stage"]), (26, "adult")
        )

    def test_missing_birth_or_capture_does_not_derive_from_recorded_day(self):
        for birth, fact in ((None, self.fact()), (1978, None), (None, None)):
            result = derive_age("young_adult", birth, fact, "2016-08-01")
            self.assertEqual(result["status"], "conflict" if birth else "unknown")
            self.assertIsNone(result["effective_stage"])
            self.assertIsNone(result["age_turned"])
            self.assertEqual(result["visual_stage"], "young_adult")

    def test_unverified_recorded_year_flags_disagreement_without_factual_age(self):
        result = derive_age("young_adult", 1978, None, "2016-08-01")
        self.assertEqual(result["status"], "conflict")
        self.assertTrue(result["recorded_date_conflict"])
        self.assertIsNone(result["effective_stage"])
        self.assertIsNone(result["age_turned"])
        self.assertEqual(result["visual_stage"], "young_adult")
        self.assertIn(
            "recorded_year_and_visual_stage_disagree_unverified_capture",
            result["reasons"],
        )
        compatible = derive_age("adult", 1978, None, "2016")
        self.assertEqual(compatible["status"], "unknown")
        self.assertFalse(compatible["recorded_date_conflict"])
        for stage, birth, recorded in (
            ("unknown", 2000, "1999"),
            ("adult", 2000, "1999"),
        ):
            prebirth = derive_age(stage, birth, None, recorded)
            self.assertEqual(prebirth["status"], "conflict")
            self.assertIsNone(prebirth["age_turned"])
        for stage, birth, recorded in (
            ("unknown", 1978, "2016"),
            ("adult", None, "2016"),
            ("adult", 1978, "bad"),
        ):
            self.assertEqual(
                derive_age(stage, birth, None, recorded)["status"], "unknown"
            )

    def test_file_date_or_uncertain_capture_are_not_factual_age(self):
        for kind, reliability in (
            ("file", "confirmed"),
            ("event", "confirmed"),
            ("capture", "uncertain"),
            ("capture", None),
        ):
            result = derive_age(
                "young_adult",
                1978,
                {
                    "semantic_kind": kind,
                    "reliability": reliability,
                    "date": "2016-08-01",
                },
            )
            self.assertEqual(result["status"], "unknown")
            self.assertIsNone(result["effective_stage"])

    def test_composite_never_uses_parent_date_for_depicted_people(self):
        result = derive_age("preschool", 2000, self.fact("2021-06-21"), composite=True)
        self.assertEqual(result["status"], "composite")
        self.assertIsNone(result["age_turned"])
        self.assertIsNone(result["effective_stage"])
        self.assertEqual(result["visual_stage"], "preschool")

    def test_prebirth_capture_conflict(self):
        result = derive_age("adult", 2000, self.fact("1999-12-31"))
        self.assertEqual(result["status"], "conflict")
        self.assertIn("capture_precedes_birth", result["reasons"])
        self.assertIsNone(result["effective_stage"])

    def test_recorded_conflict_does_not_override_reliable_capture(self):
        result = derive_age("preschool", 2000, self.fact("2005-12-04"), "2026-11-15")
        self.assertEqual(result["age_turned"], 5)
        self.assertEqual(result["effective_stage"], "preschool")
        self.assertTrue(result["recorded_date_conflict"])

    def test_invalid_and_inconsistent_capture_fail_closed(self):
        for fact in (
            self.fact("2016-02-30"),
            self.fact(True),
            self.fact("0000"),
            self.fact("2016", year=2017),
            {"semantic_kind": "capture", "reliability": "confirmed"},
        ):
            with self.subTest(fact=fact):
                result = derive_age("adult", 1978, fact)
                self.assertEqual(result["status"], "conflict")
                self.assertIsNone(result["effective_stage"])

    def test_invalid_birth_year_and_recorded_dates(self):
        for birth in (True, "1978", 0, -1, 10000):
            result = derive_age("adult", birth, self.fact())
            self.assertIsNone(result["effective_stage"])
        result = derive_age("adult", 1978, self.fact(), "not-a-date")
        self.assertEqual(result["effective_stage"], "adult")
        self.assertIn("recorded_date_invalid", result["reasons"])

    def test_person_reassignment_is_caller_resolved_not_cached_by_name(self):
        original = derive_age("adult", 1978, self.fact())
        changed = derive_age("adult", 2000, self.fact())
        missing = derive_age("adult", None, self.fact())
        self.assertEqual(original["age_turned"], 38)
        self.assertEqual(changed["effective_stage"], "teen")
        self.assertIsNone(missing["effective_stage"])

    def test_unknown_and_invalid_visual_stages_do_not_block_known_age(self):
        for raw in (None, "unknown", "not-a-stage"):
            result = derive_age(raw, 1978, self.fact())
            self.assertEqual(result["visual_stage"], raw)
            self.assertEqual(result["effective_stage"], "adult")
            self.assertFalse(result["visual_disagreement"])

    def test_pure_deterministic_json_result(self):
        args = (
            "young_adult",
            1978,
            self.fact(source="confirmed fixture", evidence_ref="fixture:1"),
            "2016",
        )
        first, second = derive_age(*args), derive_age(*args)
        self.assertEqual(
            json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True)
        )
        self.assertFalse(first["recorded_date_conflict"])


if __name__ == "__main__":
    unittest.main()
