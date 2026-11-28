"""Disposable G4-S1 query experiment; no served API or canonical schema.

Only the owned temporary Ledger and fabricated providers are accepted. Claims and
projections live in memory and are NOT production review/publication records.
"""

import copy
import hashlib
import math
import sqlite3
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from .ledger import Ledger, encoded

OWNER = "synthetic-owner"
ALBUM = "synthetic-album"
PERSON = "synthetic-adil"
FIELDS = {
    "role": ("role", "delivery_start", "outcome_end"),
    "actor": ("actor", "delivery_start", "outcome_end"),
    "result": ("outcome", "delivery_start", "outcome_end"),
    "credit": (
        "actor",
        "role",
        "outcome",
        "wicket_credit",
        "delivery_start",
        "outcome_end",
    ),
    "link": (
        "actor",
        "role",
        "outcome",
        "wicket_credit",
        "delivery_start",
        "outcome_end",
    ),
}


def digest(value: object) -> str:
    """Hash an exact synthetic record, not media content."""
    return hashlib.sha256(encoded(value).encode()).hexdigest()


class ScopeIncomplete(ValueError):
    """Abort rather than return an apparently complete prefix of a scan."""


@dataclass(frozen=True)
class Budget:
    """Fixture limits; these are not production resource allowances or SLOs."""

    rows: int = 100
    snapshot_bytes: int = 1_000_000
    response_bytes: int = 1_000_000
    seconds: float = 5.0


class SyntheticAuthorities:
    """In-memory access/native/evidence state with deterministic generations."""

    def __init__(self) -> None:
        self.epoch = 0
        self.access: set[str] = set()
        self.native: dict[str, tuple[str | None, int]] = {}
        self.evidence: dict[str, tuple[bool, int]] = {}

    def permit(self, asset: str, allowed: bool = True) -> None:
        """Simulate an access change without editing the local event."""
        self.epoch += 1
        (self.access.add if allowed else self.access.discard)(asset)

    def assign(self, native: str, person: str | None) -> None:
        """Simulate reassignment or unavailable native identity authority."""
        self.epoch += 1
        self.native[native] = (person, self.epoch)

    def retain(self, evidence: str, ready: bool = True) -> None:
        """Simulate evidence readiness/removal without accessing any bytes."""
        self.epoch += 1
        self.evidence[evidence] = (ready, self.epoch)

    def snapshot(self) -> dict:
        """Capture one coherent fabricated provider generation."""
        return copy.deepcopy(
            {
                "epoch": self.epoch,
                "access": sorted(self.access),
                "native": self.native,
                "evidence": self.evidence,
            }
        )


@dataclass(frozen=True)
class Claim:
    """Experimental support input with mandatory field/source dependencies."""

    event: str
    kind: str
    dependencies: dict[str, str]
    evidence: dict[str, tuple[bool, int]]
    native: dict[str, tuple[str | None, int]]
    target: str | None = None


class SyntheticQuery:
    """Own a disposable ledger; never accept a caller's existing database path."""

    def __init__(self) -> None:
        self._temporary = tempfile.TemporaryDirectory(prefix="cricket-query-synthetic-")
        self._path = (Path(self._temporary.name) / "ledger.sqlite3").resolve()
        self.ledger = Ledger(self._path)
        self.ledger.add_album(OWNER, ALBUM, PERSON)
        self.authorities = SyntheticAuthorities()
        self.claims: list[Claim] = []

    def close(self) -> None:
        """Remove only this experiment's owned temporary directory."""
        self._temporary.cleanup()

    def _guard(self) -> None:
        """Reject swapped ledger/provider bindings before opening any connection."""
        if self.ledger.path != self._path or not isinstance(
            self.authorities, SyntheticAuthorities
        ):
            raise PermissionError(
                "Only owned disposable ledger and synthetic providers allowed"
            )

    @staticmethod
    def _dependency(row: dict, kind: str) -> str:
        """Exclude presentation padding but bind source and observed semantics."""
        return digest(
            [
                row["asset"],
                row["fingerprint"],
                row["source_fingerprint"],
                {key: row["data"][key] for key in FIELDS[kind]},
            ]
        )

    def support(
        self,
        event: str,
        kind: str,
        *,
        evidence: str,
        native: str | None = None,
        target: str | None = None,
    ) -> Claim:
        """Capture a fabricated explicit review; generic Ledger.accept never calls this."""
        if kind not in FIELDS or (kind == "link") != (target is not None):
            raise ValueError("Expected known claim and explicit link endpoints")
        if native is not None and kind != "actor":
            raise ValueError("Native assignment supports only the actor claim")
        self._guard()
        _, rows, _ = self._snapshot(lambda: None, Budget())
        by_id = {row["id"]: row for row in rows}
        row = by_id[event]
        deps = {event: self._dependency(row, kind)}
        if target is not None:
            other = by_id[target]
            if other["asset"] != row["asset"]:
                raise ValueError(
                    "Delivery link must stay within one synthetic original"
                )
            deps[target] = self._dependency(other, kind)
        state = self.authorities.snapshot()
        ready = state["evidence"].get(evidence)
        if not ready or not ready[0]:
            raise ValueError("Supporting evidence must be synthetically ready")
        natives = {}
        if native is not None:
            assignment = state["native"].get(native)
            if (
                not assignment
                or assignment[0] is None
                or assignment[0] != row["data"]["actor"]
            ):
                raise ValueError("Native claim must match the fabricated actor")
            natives[native] = assignment
        claim = Claim(event, kind, deps, {evidence: ready}, natives, target)
        self.claims.append(claim)
        return claim

    def _snapshot(
        self,
        check: Callable[[], None],
        budget: Budget,
        allowed: list[str] | None = None,
    ) -> tuple[dict, list, dict]:
        """Read actual effective rows and full scope in one SQLite transaction."""
        self._guard()
        count = size = 0
        interrupted: list[ScopeIncomplete] = []
        parameters = (OWNER, ALBUM, *(allowed or []))
        source_filter = (
            ""
            if allowed is None
            else " AND a.id IN (" + ",".join("?" for _ in allowed) + ")"
        )
        event_filter = (
            ""
            if allowed is None
            else " AND asset IN (" + ",".join("?" for _ in allowed) + ")"
        )

        def progress() -> int:
            try:
                check()
            except ScopeIncomplete as error:
                interrupted.append(error)
                return 1
            return 0

        def account(row: dict) -> None:
            nonlocal count, size
            check()
            count += 1
            size += len(encoded(row).encode())
            if count > budget.rows:
                raise ScopeIncomplete("row_limit")
            if size > budget.snapshot_bytes:
                raise ScopeIncomplete("snapshot_byte_limit")

        try:
            with self.ledger.connect() as db:
                db.set_progress_handler(progress, 1)
                try:
                    rule = dict(
                        db.execute(
                            "SELECT * FROM albums WHERE owner=? AND id=?",
                            (OWNER, ALBUM),
                        ).fetchone()
                    )
                    sources = {}
                    for raw in db.execute(
                        "SELECT a.* FROM assets a JOIN members m ON a.owner=m.owner AND a.id=m.asset WHERE m.owner=? AND m.album=?"
                        + source_filter
                        + " ORDER BY a.id",
                        parameters,
                    ):
                        source = dict(raw)
                        account(source)
                        sources[source["id"]] = source
                    rows = []
                    for raw in db.execute(
                        "SELECT * FROM events WHERE owner=? AND album=?"
                        + event_filter
                        + " ORDER BY id",
                        parameters,
                    ):
                        row = self.ledger._effective(db, dict(raw))
                        row["source_fingerprint"] = sources[row["asset"]]["fingerprint"]
                        proposal = db.execute(
                            "SELECT * FROM proposals WHERE event=? ORDER BY id DESC LIMIT 1",
                            (row["id"],),
                        ).fetchone()
                        row["proposal"] = dict(proposal) if proposal else None
                        account(row)
                        rows.append(row)
                    return sources, rows, rule
                finally:
                    db.set_progress_handler(None, 0)
        except sqlite3.OperationalError:
            if interrupted:
                raise interrupted[0]
            raise

    def query(
        self,
        policy: str,
        *,
        run: str,
        attempt: str,
        budget: Budget = Budget(),
        projection: dict | None = None,
        clock: Callable[[], float] = time.monotonic,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> dict:
        """Evaluate Q2–Q4 from stored synthetic assertions with fail-closed budgets."""
        if policy not in {"Q2", "Q3", "Q4"} or not run or not attempt:
            raise ValueError("Expected explicit query policy and synthetic run/attempt")
        if (
            any(
                type(value) is not int or value <= 0
                for value in (budget.rows, budget.snapshot_bytes, budget.response_bytes)
            )
            or type(budget.seconds) not in (int, float)
            or not math.isfinite(budget.seconds)
            or budget.seconds <= 0
        ):
            raise ValueError("Positive fixture budgets required")
        self._guard()
        started = clock()
        traces = []

        def stage(name: str, **fields: object) -> None:
            traces.append(
                {
                    "mode": "synthetic",
                    "run": run,
                    "attempt": attempt,
                    "stage": name,
                    **fields,
                }
            )

        def check() -> None:
            if cancelled():
                raise ScopeIncomplete("cancelled")
            if clock() - started >= budget.seconds:
                raise ScopeIncomplete("deadline")

        try:
            stage("snapshot")
            check()
            first_access = self.authorities.snapshot()
            claims = copy.deepcopy(self.claims)
            sources, all_rows, rule = self._snapshot(
                check, budget, first_access["access"]
            )
            allowed = set(first_access["access"]) & sources.keys()
            sources = {key: value for key, value in sources.items() if key in allowed}
            rows = {row["id"]: row for row in all_rows if row["asset"] in allowed}
            active = {
                key: row
                for key, row in rows.items()
                if not row["dismissed"]
                and row["review_state"] != "superseded"
                and sources[row["asset"]]["kind"] == "video"
            }
            source_version_gaps = sorted(
                key
                for key, row in active.items()
                if row["fingerprint"] != row["source_fingerprint"]
            )
            eligible = {
                key: row
                for key, row in active.items()
                if row["fingerprint"] == row["source_fingerprint"]
            }
            stage("support")
            state = self.authorities.snapshot()
            support: dict[str, dict[str, list[Claim]]] = {key: {} for key in rows}
            states = []
            for claim in claims:
                check()
                if claim.event not in rows:
                    continue
                valid = all(
                    key in eligible
                    and self._dependency(eligible[key], claim.kind) == value
                    for key, value in claim.dependencies.items()
                )
                valid = valid and all(
                    state["evidence"].get(key) == value and value[0]
                    for key, value in claim.evidence.items()
                )
                valid = valid and all(
                    state["native"].get(key) == value and value[0] is not None
                    for key, value in claim.native.items()
                )
                states.append(
                    {
                        "event": claim.event,
                        "kind": claim.kind,
                        "state": "supported" if valid else "stale",
                        "claim_digest": digest(asdict(claim)),
                    }
                )
                if valid:
                    support[claim.event].setdefault(claim.kind, []).append(claim)
            stage("predicate_grouping")
            matched = []
            match_paths: dict[str, list[set[str]]] = {}
            unknown = list(source_version_gaps)
            for key, row in eligible.items():
                check()
                data, supported = row["data"], support[key]
                bowling = (
                    data["role"] == "bowling"
                    and data["actor"] == PERSON
                    and all(k in supported for k in ("actor", "role"))
                )
                hit = bowling and policy == "Q2"
                paths = [{key}] if hit else []
                if bowling and policy in {"Q3", "Q4"}:
                    for link in supported.get("link", []):
                        outcome = eligible[link.target]
                        result = outcome["data"]
                        result_support = support[link.target]
                        if "result" not in result_support:
                            continue
                        if policy == "Q3":
                            linked_hit = (
                                result["outcome"] == "dismissal"
                                and result["wicket_credit"] == "bowler"
                                and result["actor"] == data["actor"]
                                and "credit" in result_support
                            )
                        else:
                            linked_hit = result["outcome"] == "run_out"
                        if linked_hit:
                            paths.append({key, link.target})
                            hit = True
                match_paths[key] = paths
                (matched if hit else unknown).append(key)
            # Enumerate authorized current scope BEFORE consulting the simulated projection.
            current = {
                "sources": {key: digest(value) for key, value in sources.items()},
                "events": {
                    key: {
                        "asset": row["asset"],
                        "digest": digest(
                            [row, rule, [s for s in states if s["event"] == key]]
                        ),
                    }
                    for key, row in rows.items()
                },
            }
            coverage = {
                "source_version_mismatched_events": source_version_gaps,
                "missing_sources": [],
                "stale_sources": [],
                "missing_events": [],
                "stale_events": [],
                "removed_events": [],
            }
            if projection is not None:
                coverage["missing_sources"] = sorted(
                    set(current["sources"]) - projection["sources"].keys()
                )
                coverage["stale_sources"] = sorted(
                    key
                    for key, value in current["sources"].items()
                    if key in projection["sources"]
                    and projection["sources"][key] != value
                )
                coverage["missing_events"] = sorted(
                    set(current["events"]) - projection["events"].keys()
                )
                coverage["stale_events"] = sorted(
                    key
                    for key, value in current["events"].items()
                    if key in projection["events"]
                    and (
                        projection["events"][key] != value
                        or projection["sources"].get(value["asset"])
                        != current["sources"][value["asset"]]
                    )
                )
                coverage["removed_events"] = sorted(
                    key
                    for key, value in projection["events"].items()
                    if value["asset"] in allowed and key not in current["events"]
                )
                withheld = set(coverage["missing_events"] + coverage["stale_events"])
                matched = [
                    key
                    for key in matched
                    if any(
                        not (path & withheld)
                        and all(
                            rows[endpoint]["asset"]
                            not in coverage["missing_sources"]
                            + coverage["stale_sources"]
                            for endpoint in path
                        )
                        for path in match_paths[key]
                    )
                ]
            groups: dict[str, list[str]] = {}
            for key in matched:
                check()
                groups.setdefault(rows[key]["asset"], []).append(key)
            stage("response")
            final = self.authorities.snapshot()
            if (
                first_access["access"] != state["access"]
                or final != state
                or claims != self.claims
            ):
                raise ScopeIncomplete("dependencies_changed")
            check()
            result = {
                "mode": "synthetic",
                "view": (
                    "simulated_projection"
                    if projection is not None
                    else "local_effective"
                ),
                "status": "partial" if any(coverage.values()) else "complete",
                "matches": matched,
                "groups": groups,
                "unmatched_or_unknown": unknown,
                "claim_states": states,
                "coverage": coverage,
                "scope": current,
                "watermark": {
                    "local": digest([sources, list(rows.values()), rule, states]),
                    "authorities": state["epoch"],
                },
                "trace": traces,
            }
            if len(encoded(result).encode()) > budget.response_bytes:
                raise ScopeIncomplete("response_byte_limit")
            check()
            return result
        except ScopeIncomplete as error:
            stage("incomplete", reason=str(error))
            return {
                "mode": "synthetic",
                "status": "incomplete",
                "reason": str(error),
                "matches": [],
                "groups": {},
                "coverage": "unknown",
                "trace": traces,
            }
