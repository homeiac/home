"""Derive calendar-year age from explicit facts without changing visual evidence.

These rules know neither names nor person IDs. Callers must supply birth evidence
for the currently assigned person and capture evidence for the depicted moment.
Recorded file dates and composite-image dates never substitute for that evidence.
"""

import re
from datetime import date

VERSION = "confirmed-calendar-year-age-v1"
AGE_MAP = (
    (0, 2, "baby_toddler"),
    (3, 5, "preschool"),
    (6, 12, "school_age"),
    (13, 17, "teen"),
    (18, 25, "young_adult"),
    (26, None, "adult"),
)
KNOWN_STAGES = frozenset(row[2] for row in AGE_MAP)


def stage_for_age(age_turned: int) -> str:
    """Map the age reached in a calendar year using the approved category map."""
    if type(age_turned) is not int or age_turned < 0:
        raise ValueError("Age must be a nonnegative integer")
    return next(
        stage
        for minimum, maximum, stage in AGE_MAP
        if minimum <= age_turned and (maximum is None or age_turned <= maximum)
    )


def _year(value: object) -> int | None:
    """Accept an explicit calendar year or valid ISO date; never infer timestamps."""
    if type(value) is int:
        return value if 1 <= value <= 9999 else None
    if not isinstance(value, str):
        return None
    if re.fullmatch(r"[0-9]{4}", value):
        year = int(value)
        return year if year else None
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return None
    try:
        return date.fromisoformat(value).year
    except ValueError:
        return None


def _unverified_recorded(result: dict, birth_year: int | None) -> dict:
    """Flag inconsistent evidence without promoting the recorded date to capture."""
    if type(birth_year) is not int or not 1 <= birth_year <= 9999:
        return result
    recorded_year = _year(result["provenance"]["recorded_date"])
    if recorded_year is None:
        return result
    possible_age = recorded_year - birth_year
    if possible_age < 0 or (
        result["visual_stage"] in KNOWN_STAGES
        and stage_for_age(possible_age) != result["visual_stage"]
    ):
        result.update(status="conflict", recorded_date_conflict=True)
        result["reasons"].append(
            "recorded_year_and_visual_stage_disagree_unverified_capture"
        )
    return result


def derive_age(
    raw_stage: str | None,
    birth_year: int | None = None,
    capture_fact: dict | None = None,
    recorded_date: str | None = None,
    composite: bool = False,
) -> dict:
    """Return separately sourced factual age and unmodified visual-stage evidence.

    ``capture_fact`` must declare ``semantic_kind='capture'``, reliability
    ``confirmed`` or ``corroborated``, and ``date`` (ISO date/calendar year) or
    ``year`` (integer/calendar year). Optional source/evidence_ref/revision fields
    are carried as provenance. ``age_turned`` means the age reached during the
    capture year, not exact age on the capture day. Missing or disputed evidence
    produces no factual age/category; the visual estimate remains separate.
    """
    result = {
        "rule_version": VERSION,
        "status": "unknown",
        "effective_stage": None,
        "age_turned": None,
        "visual_stage": raw_stage,
        "visual_disagreement": False,
        "recorded_date_conflict": False,
        "basis": "capture year and confirmed person birth year required",
        "provenance": {
            "birth_year": birth_year,
            "recorded_date": recorded_date,
            "capture": None,
            "age_convention": "age reached during the capture calendar year",
            "map_version": VERSION,
        },
        "reasons": [],
    }
    reasons = result["reasons"]
    if raw_stage not in KNOWN_STAGES | {None, "unknown"}:
        reasons.append("invalid_visual_stage")
    if composite:
        result.update(status="composite", basis="component capture dates required")
        reasons.append("composite_requires_component_capture_evidence")
        return result
    if type(birth_year) is not int or not 1 <= birth_year <= 9999:
        reasons.append("birth_year_unavailable_or_invalid")
    if not isinstance(capture_fact, dict):
        reasons.append("capture_evidence_unavailable")
        return _unverified_recorded(result, birth_year)
    result["provenance"]["capture"] = {
        key: capture_fact[key]
        for key in (
            "semantic_kind",
            "reliability",
            "date",
            "year",
            "source",
            "evidence_ref",
            "revision",
        )
        if key in capture_fact
    }
    if capture_fact.get("semantic_kind") != "capture":
        reasons.append("date_is_not_capture_evidence")
        return _unverified_recorded(result, birth_year)
    if capture_fact.get("reliability") not in {"confirmed", "corroborated"}:
        reasons.append("capture_date_not_reliable")
        return _unverified_recorded(result, birth_year)
    declared = [capture_fact[key] for key in ("date", "year") if key in capture_fact]
    years = [_year(value) for value in declared]
    if not years or None in years or len(set(years)) != 1:
        reasons.append("capture_date_invalid_or_inconsistent")
        result["status"] = "conflict"
        return result
    capture_year = years[0]
    result["provenance"]["capture"]["capture_year"] = capture_year
    if recorded_date is not None:
        recorded_year = _year(recorded_date)
        if recorded_year is None:
            reasons.append("recorded_date_invalid")
        elif recorded_year != capture_year:
            result["recorded_date_conflict"] = True
            reasons.append("recorded_year_differs_from_capture_year")
    if "birth_year_unavailable_or_invalid" in reasons:
        return result
    age_turned = capture_year - birth_year
    if age_turned < 0:
        result.update(status="conflict", basis="capture year precedes birth year")
        reasons.append("capture_precedes_birth")
        return result
    stage = stage_for_age(age_turned)
    result.update(
        status="derived",
        effective_stage=stage,
        age_turned=age_turned,
        visual_disagreement=raw_stage in KNOWN_STAGES and raw_stage != stage,
        basis="reliable capture year and confirmed birth year; calendar-year convention",
    )
    if result["visual_disagreement"]:
        reasons.append("visual_stage_disagrees_with_reliable_age")
    return result
