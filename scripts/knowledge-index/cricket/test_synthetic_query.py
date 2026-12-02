"""G4-S1 mechanics only: fabricated claims, actual disposable Ledger, no media."""

import copy
import sqlite3
import unittest
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cricket.ledger import Conflict
from cricket.reconcile import reconcile
from cricket.synthetic_query import ALBUM, OWNER, PERSON, Budget, SyntheticQuery
from cricket.test_ledger import delivery


class SyntheticQueryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.guards = {}
        # Actual entry points fail on call; accidental imports alone cannot earn a pass.
        for target in (
            "socket.socket",
            "socket.getaddrinfo",
            "subprocess.Popen",
            "urllib.request.urlopen",
            "cricket.prepare.prepare",
            "cricket.evidence.extract",
            "cricket.trial.analyze_one",
            "cricket.worker.process",
            "cricket.publication.Publisher",
            "cricket.openlabel.publish",
        ):
            self.guards[target] = self.stack.enter_context(
                patch(target, side_effect=AssertionError(target))
            )
        self.adapter = SyntheticQuery()
        self.addCleanup(self.adapter.close)
        self.db = self.adapter.ledger
        self.provider = self.adapter.authorities
        self.db.add_asset(OWNER, ALBUM, "source", "video", 120, "synthetic-v1")
        self.provider.permit("source")
        self.provider.retain("evidence")
        self.event = self.db.create_event(
            OWNER,
            ALBUM,
            "source",
            delivery(
                actor=PERSON,
                role="bowling",
                outcome="dismissal",
                wicket_credit="bowler",
            ),
        )
        original = sqlite3.connect

        def only_owned(
            database: object, *args: object, **kwargs: object
        ) -> sqlite3.Connection:
            self.assertEqual(Path(str(database)).resolve(), self.db.path)
            return original(database, *args, **kwargs)

        self.stack.enter_context(patch("sqlite3.connect", side_effect=only_owned))

    def tearDown(self) -> None:
        for guard in self.guards.values():
            guard.assert_not_called()

    def query(self, policy: str = "Q3", **kwargs: object) -> dict:
        return self.adapter.query(
            policy, run="synthetic-run", attempt="synthetic-attempt", **kwargs
        )

    def support(self, *kinds: str, event: str | None = None, **kwargs: object) -> None:
        for kind in kinds:
            self.adapter.support(
                event or self.event, kind, evidence="evidence", **kwargs
            )

    def reviewed_wicket(self) -> None:
        self.support("role", "actor", "result", "credit")
        self.support("link", target=self.event)

    def revise(self, **kwargs: object) -> dict:
        row = self.db.get(OWNER, self.event)
        return self.db.revise(OWNER, self.event, row["revision"], **kwargs)

    def test_generic_accept_does_not_manufacture_support(self) -> None:
        self.revise(action="accept")
        self.assertEqual(self.query()["matches"], [])
        self.support("role", "actor", "result")
        self.support("link", target=self.event)
        self.assertEqual(self.query()["matches"], [])
        self.support("credit")
        result = self.query()
        self.assertEqual(result["matches"], [self.event])
        self.assertEqual(result["groups"], {"source": [self.event]})
        self.assertEqual(
            [s["stage"] for s in result["trace"]],
            ["snapshot", "support", "predicate_grouping", "response"],
        )
        self.assertTrue(
            all(
                s["mode"] == "synthetic"
                and s["run"] == "synthetic-run"
                and s["attempt"] == "synthetic-attempt"
                for s in result["trace"]
            )
        )

    def test_unknown_other_actor_and_unsupported_role_do_not_match(self) -> None:
        self.reviewed_wicket()
        for actor in (None, "synthetic-other"):
            self.revise(patch={"actor": actor})
            self.support("actor")
            for policy in ("Q2", "Q3", "Q4"):
                self.assertEqual(self.query(policy)["matches"], [])
        self.revise(patch={"actor": PERSON})
        self.adapter.claims.clear()
        self.support("actor")
        self.assertEqual(self.query("Q2")["matches"], [])

    def test_unrelated_wicket_requires_explicit_supported_link(self) -> None:
        self.revise(patch={"outcome": "other", "wicket_credit": "unknown"})
        self.support("role", "actor")
        later = self.db.create_event(
            OWNER,
            ALBUM,
            "source",
            delivery(
                actor=PERSON,
                role="bowling",
                outcome="dismissal",
                wicket_credit="bowler",
                delivery_start=90,
                outcome_end=100,
                start=70,
                end=110,
            ),
        )
        self.support("result", "credit", event=later)
        self.assertEqual(self.query("Q2")["matches"], [self.event])
        self.assertEqual(self.query()["matches"], [])
        # No proximity/padded-interval fallback creates a delivery link.
        self.assertEqual(self.query("Q4")["matches"], [])

    def test_completed_runout_inherits_q2_and_excludes_attempts(self) -> None:
        self.revise(patch={"outcome": "run_out", "wicket_credit": "run_out"})
        self.support("actor", "result")
        self.support("link", target=self.event)
        self.assertEqual(self.query("Q4")["matches"], [])
        self.support("role")
        self.assertEqual(self.query("Q4")["matches"], [self.event])
        self.assertEqual(self.query("Q3")["matches"], [])
        self.revise(patch={"outcome": "attempted_run_out", "wicket_credit": "unknown"})
        self.support("result")
        self.support("link", target=self.event)
        self.assertEqual(self.query("Q4")["matches"], [])

    def test_distinct_explicit_outcome_endpoint_and_credit_actor(self) -> None:
        outcome = self.db.create_event(
            OWNER,
            ALBUM,
            "source",
            delivery(
                actor="synthetic-other",
                role="bowling",
                outcome="dismissal",
                wicket_credit="bowler",
            ),
        )
        self.support("role", "actor")
        self.support("result", "credit", event=outcome)
        self.support("link", target=outcome)
        self.assertEqual(self.query()["matches"], [])
        row = self.db.get(OWNER, outcome)
        self.db.revise(OWNER, outcome, row["revision"], patch={"actor": PERSON})
        self.support("credit", event=outcome)
        self.support("link", target=outcome)
        self.assertEqual(self.query()["matches"], [self.event])

    def test_correction_entry_exit_clear_dismiss_undo_and_padding(self) -> None:
        self.reviewed_wicket()
        self.revise(patch={"start": 1})
        self.assertEqual(self.query()["matches"], [self.event])
        self.revise(patch={"actor": None})
        self.assertEqual(self.query()["matches"], [])
        self.revise(action="undo")
        self.assertEqual(self.query()["matches"], [self.event])
        self.revise(action="dismiss")
        self.assertEqual(self.query()["matches"], [])
        self.revise(action="restore")
        self.assertEqual(self.query()["matches"], [self.event])
        self.revise(patch={"role": "other", "wicket_credit": "unknown"})
        self.assertEqual(self.query("Q2")["matches"], [])
        self.revise(patch={"role": "bowling"})
        self.support("role", "actor")
        self.assertEqual(self.query("Q2")["matches"], [self.event])

    def test_outcome_credit_and_observed_anchor_edits_invalidate_dependents(
        self,
    ) -> None:
        self.reviewed_wicket()
        for patch_value in (
            {"wicket_credit": "unknown"},
            {"outcome": "unknown", "wicket_credit": "unknown"},
            {"delivery_start": None},
            {"outcome_end": 56},
        ):
            with self.subTest(patch=patch_value):
                self.revise(patch=patch_value)
                self.assertEqual(self.query()["matches"], [])
                self.revise(action="undo")
                self.assertEqual(self.query()["matches"], [self.event])

    def test_scalar_conflicts_atomic_and_new_proposals_advance_revision(self) -> None:
        before = self.db.get(OWNER, self.event)
        with self.assertRaises(ValueError):
            self.revise(patch={"role": "batting"})
        self.assertEqual(self.db.get(OWNER, self.event), before)
        self.db.propose(
            OWNER,
            self.event,
            before["data"],
            evidence={},
            model="synthetic",
            version="fixture",
            run="new-proposal",
        )
        self.assertGreater(
            self.db.get(OWNER, self.event)["revision"], before["revision"]
        )
        with self.assertRaises(Conflict):
            self.db.revise(OWNER, self.event, before["revision"], patch={"actor": None})

    def test_native_change_without_edit_and_independent_review(self) -> None:
        self.provider.assign("synthetic-face", PERSON)
        self.support("actor", native="synthetic-face")
        self.support("role", "result", "credit")
        self.support("link", target=self.event)
        before = self.db.get(OWNER, self.event)
        projected = self.query()["scope"]
        self.provider.assign("synthetic-face", "synthetic-other")
        self.assertEqual(self.db.get(OWNER, self.event), before)
        self.assertEqual(self.query()["matches"], [])
        self.assertEqual(self.query(projection=projected)["matches"], [])
        self.support(
            "actor"
        )  # Independent explicit application assertion, not face reassignment.
        self.assertEqual(self.query()["matches"], [self.event])
        self.provider.assign("synthetic-face", None)
        self.assertEqual(self.query()["matches"], [self.event])

    def test_evidence_unavailable_without_edit_keeps_values(self) -> None:
        self.reviewed_wicket()
        before = self.db.get(OWNER, self.event)
        self.provider.retain("evidence", False)
        self.assertEqual(self.query()["matches"], [])
        self.assertEqual(self.db.get(OWNER, self.event), before)
        self.provider.retain("evidence")
        self.assertEqual(self.query()["matches"], [])  # A new generation needs review.

    def test_local_source_version_gap_is_accounted_with_or_without_claims(self) -> None:
        for claims in (False, True):
            with self.subTest(claims=claims):
                with self.db.connect(write=True) as db:
                    db.execute(
                        "UPDATE assets SET fingerprint='synthetic-v1' WHERE owner=?",
                        (OWNER,),
                    )
                if claims:
                    self.reviewed_wicket()
                before = self.db.get(OWNER, self.event)
                with self.db.connect(write=True) as db:
                    db.execute(
                        "UPDATE assets SET fingerprint='synthetic-v2' WHERE owner=?",
                        (OWNER,),
                    )
                self.assertEqual(self.db.get(OWNER, self.event), before)
                for policy in ("Q2", "Q3", "Q4"):
                    result = self.query(policy)
                    self.assertEqual(result["status"], "partial")
                    self.assertEqual(result["matches"], [])
                    self.assertEqual(result["unmatched_or_unknown"], [self.event])
                    self.assertEqual(
                        result["coverage"]["source_version_mismatched_events"],
                        [self.event],
                    )
                    self.assertIn(self.event, result["scope"]["events"])
                    projected = self.query(policy, projection=result["scope"])
                    self.assertEqual(projected["status"], "partial")
                    self.assertEqual(
                        projected["coverage"]["source_version_mismatched_events"],
                        [self.event],
                    )
                if not claims:
                    self.assertEqual(result["claim_states"], [])
                with self.db.connect(write=True) as db:
                    db.execute(
                        "UPDATE assets SET fingerprint='synthetic-v1' WHERE owner=?",
                        (OWNER,),
                    )
                restored = self.query()
                self.assertEqual(restored["status"], "complete")
                self.assertEqual(restored["matches"], [self.event] if claims else [])

    def test_source_version_gap_preserves_intentional_exclusions(self) -> None:
        with self.db.connect(write=True) as db:
            db.execute(
                "UPDATE assets SET fingerprint='synthetic-v2' WHERE owner=?",
                (OWNER,),
            )
        for exclusion in ("denied", "dismissed", "superseded"):
            with self.subTest(exclusion=exclusion):
                self.provider.permit("source", exclusion != "denied")
                with self.db.connect(write=True) as db:
                    db.execute(
                        "UPDATE events SET dismissed=?, review_state=? WHERE id=?",
                        (
                            int(exclusion == "dismissed"),
                            "superseded" if exclusion == "superseded" else "suggested",
                            self.event,
                        ),
                    )
                result = self.query()
                self.assertEqual(result["status"], "complete")
                self.assertEqual(result["matches"], [])
                self.assertEqual(result["unmatched_or_unknown"], [])
                self.assertEqual(
                    result["coverage"]["source_version_mismatched_events"], []
                )
                self.assertEqual(
                    self.event in result["scope"]["events"], exclusion != "denied"
                )

    def test_projection_scope_detects_new_source_manual_event_and_stale_receipt(
        self,
    ) -> None:
        self.reviewed_wicket()
        projected = self.query()["scope"]
        self.db.add_asset(
            OWNER, ALBUM, "new-empty-source", "video", 12, "synthetic-new"
        )
        self.provider.permit("new-empty-source")
        manual = self.db.create_event(
            OWNER, ALBUM, "source", delivery(actor=PERSON), manual=True
        )
        result = self.query(projection=projected)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["coverage"]["missing_sources"], ["new-empty-source"])
        self.assertEqual(result["coverage"]["missing_events"], [manual])
        self.revise(patch={"start": 2})
        result = self.query(projection=projected)
        self.assertIn(self.event, result["coverage"]["stale_events"])
        self.assertEqual(result["matches"], [])
        self.assertEqual(self.query()["matches"], [self.event])

    def test_projection_requires_current_support_for_both_linked_endpoints(
        self,
    ) -> None:
        self.support("role", "actor")
        for policy, outcome, credit in (
            ("Q3", "dismissal", "bowler"),
            ("Q4", "run_out", "run_out"),
        ):
            with self.subTest(policy=policy):
                target = self.db.create_event(
                    OWNER,
                    ALBUM,
                    "source",
                    delivery(
                        actor=PERSON,
                        role="bowling",
                        outcome=outcome,
                        wicket_credit=credit,
                    ),
                )
                self.support("link", target=target)
                old = self.query(policy)["scope"]
                self.support("result", "credit", event=target)
                self.assertIn(self.event, self.query(policy)["matches"])
                result = self.query(policy, projection=old)
                self.assertIn(target, result["coverage"]["stale_events"])
                self.assertNotIn(self.event, result["coverage"]["stale_events"])
                self.assertNotIn(self.event, result["matches"])
                fresh = self.query(policy)["scope"]
                self.assertIn(
                    self.event, self.query(policy, projection=fresh)["matches"]
                )
                missing_target = copy.deepcopy(fresh)
                del missing_target["events"][target]
                self.assertNotIn(
                    self.event, self.query(policy, projection=missing_target)["matches"]
                )

    def test_denied_scope_cannot_consume_authorized_scan_budget(self) -> None:
        self.reviewed_wicket()
        before = self.query(budget=Budget(rows=2))
        self.db.add_asset(OWNER, ALBUM, "denied", "video", 120, "synthetic-denied")
        self.db.create_event(OWNER, ALBUM, "denied", delivery())
        after = self.query(budget=Budget(rows=2))
        self.assertEqual(after, before)

    def test_nonfinite_or_noninteger_budgets_are_rejected(self) -> None:
        for field, value in (
            ("seconds", float("nan")),
            ("seconds", float("inf")),
            ("seconds", True),
            ("rows", 2.5),
            ("rows", True),
            ("snapshot_bytes", 1.5),
            ("response_bytes", "100"),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.query(budget=replace(Budget(), **{field: value}))

    def test_cancellation_during_response_encoding_discards_matches(self) -> None:
        from cricket.synthetic_query import encoded

        self.reviewed_wicket()
        cancelled = False

        def encode_and_cancel(value: object) -> str:
            nonlocal cancelled
            result = encoded(value)
            if isinstance(value, dict) and "watermark" in value and "trace" in value:
                cancelled = True
            return result

        with patch("cricket.synthetic_query.encoded", side_effect=encode_and_cancel):
            result = self.query(cancelled=lambda: cancelled)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["matches"], [])

    def test_revoked_sources_do_not_leak_projection_counts_or_claims(self) -> None:
        self.reviewed_wicket()
        projected = self.query()["scope"]
        self.provider.permit("source", False)
        result = self.query(projection=projected)
        self.assertEqual(result["matches"], [])
        self.assertEqual(result["claim_states"], [])
        self.assertEqual(result["scope"], {"sources": {}, "events": {}})
        self.assertFalse(any(result["coverage"].values()))

    def test_actual_reconciliation_keeps_manual_corrections_and_stable_id(self) -> None:
        self.reviewed_wicket()
        self.revise(patch={"actor": None})
        row = self.db.get(OWNER, self.event)
        item = {
            "data": {**row["data"], "actor": PERSON},
            "observed_start": 30,
            "observed_end": 55,
            "evidence": {},
        }
        reconcile(
            self.db,
            OWNER,
            ALBUM,
            "source",
            "synthetic-v1",
            [item],
            model="synthetic",
            version="fixture",
            run="reconcile-rerun",
        )
        self.assertEqual(self.db.list_events(OWNER, ALBUM)[0]["id"], self.event)
        self.assertIsNone(self.db.get(OWNER, self.event)["data"]["actor"])
        self.assertEqual(self.query()["matches"], [])

    def test_limits_never_return_a_matching_prefix(self) -> None:
        self.reviewed_wicket()
        self.assertEqual(self.query(budget=Budget(rows=2))["matches"], [self.event])
        self.assertEqual(self.query(budget=Budget(rows=3))["matches"], [self.event])
        for budget, reason in (
            (Budget(rows=1), "row_limit"),
            (Budget(snapshot_bytes=1), "snapshot_byte_limit"),
            (Budget(response_bytes=1), "response_byte_limit"),
        ):
            with self.subTest(reason=reason):
                result = self.query(budget=budget)
                self.assertEqual(
                    (result["status"], result["reason"], result["matches"]),
                    ("incomplete", reason, []),
                )
                self.assertEqual(result["coverage"], "unknown")

    def test_deadline_and_cancel_during_sql_and_grouping(self) -> None:
        self.reviewed_wicket()
        for at in (1, 30):
            count = 0

            def cancel() -> bool:
                nonlocal count
                count += 1
                return count >= at

            result = self.query(cancelled=cancel)
            self.assertEqual(result["reason"], "cancelled")
            self.assertEqual(result["matches"], [])
        ticks = iter([0.0, 10.0])
        self.assertEqual(self.query(clock=lambda: next(ticks))["reason"], "deadline")
        # Inspect the actual call stack only to inject cancellation in grouping.
        import inspect

        def during_grouping() -> bool:
            return any(
                frame.function == "query"
                and frame.frame.f_locals.get("traces", [{}])[-1].get("stage")
                == "predicate_grouping"
                for frame in inspect.stack()
            )

        self.assertEqual(self.query(cancelled=during_grouping)["reason"], "cancelled")

    def test_provider_change_during_response_discards_result(self) -> None:
        self.reviewed_wicket()
        original = self.provider.snapshot
        calls = 0

        def racing() -> dict:
            nonlocal calls
            calls += 1
            if calls == 3:
                self.provider.assign("synthetic-face", "other")
            return original()

        with patch.object(self.provider, "snapshot", side_effect=racing):
            result = self.query()
        self.assertEqual(result["reason"], "dependencies_changed")
        self.assertEqual(result["matches"], [])

    def test_external_path_rejected_before_sql_and_invalid_inputs(self) -> None:
        old = self.adapter.ledger
        self.adapter.ledger = SimpleNamespace(path=Path("/not-an-authorized-ledger"))
        with self.assertRaises(PermissionError):
            self.query()
        self.adapter.ledger = old
        for bad in ("Q0", "unknown"):
            with self.assertRaises(ValueError):
                self.query(bad)
        with self.assertRaises(ValueError):
            self.query(budget=Budget(rows=0))
        for kind, kwargs in (
            ("bad", {}),
            ("link", {}),
            ("role", {"native": "face"}),
            ("actor", {"native": "absent"}),
        ):
            with self.assertRaises(ValueError):
                self.support(kind, **kwargs)

    def test_support_requires_same_source_and_ready_evidence(self) -> None:
        self.db.add_asset(OWNER, ALBUM, "other", "video", 120, "synthetic-other")
        other = self.db.create_event(OWNER, ALBUM, "other", delivery())
        with self.assertRaises(ValueError):
            self.support("link", target=other)
        self.provider.retain("evidence", False)
        with self.assertRaises(ValueError):
            self.support("role")

    def test_database_failure_is_not_recast_as_complete_or_budget_exhaustion(
        self,
    ) -> None:
        with self.db.connect(True) as db:
            db.execute("DROP TABLE proposals")
        with self.assertRaises(sqlite3.OperationalError):
            self.query()

    def test_projection_withholds_source_and_rule_changes_without_event_edit(
        self,
    ) -> None:
        self.reviewed_wicket()
        old = self.query()["scope"]
        before = self.db.get(OWNER, self.event)
        with self.db.connect(True) as db:
            db.execute(
                "UPDATE albums SET default_batter=?,rule_revision=rule_revision+1 WHERE owner=? AND id=?",
                ("synthetic-other", OWNER, ALBUM),
            )
        result = self.query(projection=old)
        self.assertEqual(self.db.get(OWNER, self.event), before)
        self.assertIn(self.event, result["coverage"]["stale_events"])
        self.assertEqual(result["matches"], [])
        self.assertEqual(
            self.query()["matches"], [self.event]
        )  # Explicit review doesn't depend on batting rule.
        with self.db.connect(True) as db:
            db.execute(
                "UPDATE assets SET fingerprint='synthetic-v2' WHERE owner=? AND id='source'",
                (OWNER,),
            )
        result = self.query(projection=old)
        self.assertEqual(result["coverage"]["stale_sources"], ["source"])
        self.assertEqual(result["matches"], [])

    def test_unaffected_projection_match_survives_another_stale_endpoint(self) -> None:
        self.reviewed_wicket()
        action = self.db.create_event(
            OWNER, ALBUM, "source", delivery(actor=PERSON, role="bowling")
        )
        target = self.db.create_event(
            OWNER,
            ALBUM,
            "source",
            delivery(
                actor=PERSON,
                role="bowling",
                outcome="dismissal",
                wicket_credit="bowler",
            ),
        )
        self.support("role", "actor", event=action)
        self.support("link", event=action, target=target)
        old = self.query()["scope"]
        self.support("result", "credit", event=target)
        result = self.query(projection=old)
        self.assertEqual(result["matches"], [self.event])
        self.assertIn(target, result["coverage"]["stale_events"])

    def test_guards_fail_before_dispatch_and_are_not_only_counters(self) -> None:
        for target, guard in self.guards.items():
            with self.subTest(guard=target), self.assertRaises(AssertionError):
                guard()
            guard.reset_mock()


if __name__ == "__main__":
    unittest.main()
