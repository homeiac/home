"""Enrich current native faces with effective age tags in the published identity snapshot."""

import argparse
import json
import os
import sqlite3
import time
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from uuid import UUID

from age_camera_history import camera_clock_conflicts
from age_rules import AGE_MAP, KNOWN_STAGES, derive_age, stage_for_age
from review_openlabel import atomic_page


def read(path: Path) -> dict:
    return json.loads(path.read_text())


def bind_births(root: Path, births: list[str]) -> None:
    """Resolve explicitly confirmed labels once; future joins use native group IDs."""
    path = root / "age-birth-facts.json"
    with closing(
        sqlite3.connect(
            (root / "reader-identity.sqlite3").as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        owner, library, stamp = db.execute("SELECT * FROM metadata").fetchone()
        if not 0 <= time.time() - stamp < 900:
            raise ValueError("Current identities required")
        data = read(path) if path.exists() else {"scope": [owner, library], "years": {}}
        if data["scope"] != [owner, library]:
            raise ValueError("Birth fact scope changed")
        for entry in births:
            name, year = entry.rsplit("=", 1)
            rows = db.execute(
                "SELECT DISTINCT person FROM faces WHERE name=? AND person IS NOT NULL",
                (name,),
            ).fetchall()
            if len(rows) != 1 or not 1850 <= int(year) <= time.localtime().tm_year:
                raise ValueError(
                    "Unique current named person and valid birth year required"
                )
            data["years"][rows[0][0]] = int(year)
    atomic_page(path, json.dumps(data))


def owner_facts(pilot: Path) -> tuple[dict, set, set, dict]:
    folder = pilot / "album-life-stage-pilot"
    approved = read(folder / "owner-photo-facts.json")
    disputed = {
        k
        for k, v in read(pilot / "timeline-corroborated-age-evidence.json")[
            "assets"
        ].items()
        if v["date_status"] == "owner disputed"
    }
    composite = set(read(folder / "composite-types.json"))
    subjects = {
        r["asset"]: r["subject"]["person_id"]
        for r in read(folder / "identity-descriptions.json")["age"]
        if r.get("subject", {}).get("person_id")
        and type((r.get("owner") or {}).get("age")) is int
        and r["owner"]["age"] == approved.get(r["asset"], {}).get("age")
    }
    return approved, disputed, composite, subjects


def effective_tag(visual, birth, capture, recorded, composite, reason=None):
    if (
        reason
        in {"owner_disputed_capture", "camera_sequence_conflicts_with_reviewed_dates"}
        and capture
    ):
        # Two matching clocks can repeat the same wrong date. Keep their values
        # for review, but never count that pair as evidence of a model error.
        capture = {**capture, "reliability": "disputed"}
    tag = derive_age(visual, birth, capture, recorded, composite)
    if reason and not composite:
        tag.update(status="conflict", effective_stage=None, age_turned=None)
        tag["reasons"].append(reason)
    elif not composite and birth is None and visual in KNOWN_STAGES:
        tag.update(
            status="visual_only", effective_stage=visual, basis="visual estimate"
        )
    return tag


def relative_review(saved, identities, years, asset, checksum):
    """A same-age review applies only to the original pair and pictured moment."""
    prior = saved.get("age_tag", {})
    prov = prior.get("provenance", {})
    ref = prov.get("reference_face")
    if (
        not ref
        or prior.get("profile") != "reviewed-photo-age-v1"
        or prior.get("source_checksum") != checksum
    ):
        return None
    ref_person = prov.get("reference_person")
    if identities.get(ref) != (asset, ref_person) or ref_person not in years:
        return None
    return prior


def fill(db: sqlite3.Connection, root: Path, pilot: Path, pg) -> dict:
    """Build in the unpublished DB; one atomic rename exposes faces and tags together."""
    start = time.monotonic()
    owner, library, _ = db.execute("SELECT * FROM metadata").fetchone()
    facts = (
        read(root / "age-birth-facts.json")
        if (root / "age-birth-facts.json").exists()
        else {"scope": [owner, library], "years": {}}
    )
    if facts["scope"] != [owner, library] or read(pilot / "scope.json") != [
        owner,
        library,
    ]:
        raise ValueError("Age enrichment authority scope differs")
    registered = pg(f"""SELECT json_build_array("personGroupId",extract(year from "birthDate")::int)
        FROM person WHERE "ownerId"='{UUID(owner)}' AND NOT "isHidden" AND "birthDate" IS NOT NULL;""")
    evidence = defaultdict(set)
    for person, year in [*registered, *facts["years"].items()]:
        if person and type(year) is int:
            evidence[person].add(year)
    years = {p: next(iter(v)) for p, v in evidence.items() if len(v) == 1}
    approved, disputed, composites, subjects = owner_facts(pilot)
    capture_path = root / "age-capture-evidence.json"
    captures = read(capture_path) if capture_path.exists() else {}
    identities = {
        f: (a, p) for f, a, p in db.execute("SELECT face,photo,person FROM faces")
    }
    multiplicity = Counter(identities.values())
    previous_tags = {}
    live = root / "reader-identity.sqlite3"
    if live.exists():
        with closing(sqlite3.connect(live.as_uri() + "?mode=ro", uri=True)) as prior_db:
            if prior_db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='face_age_tags'"
            ).fetchone():
                previous_tags = dict(
                    prior_db.execute("SELECT face,stage FROM face_age_tags")
                )
    db.execute(
        "ATTACH DATABASE ? AS raw", ((root / "library.sqlite3").as_uri() + "?mode=ro",)
    )
    if db.execute("SELECT owner,library FROM raw.scope").fetchone() != (owner, library):
        raise ValueError("Raw checkpoint scope differs")
    db.execute("""CREATE TABLE face_age_tags(face TEXT PRIMARY KEY REFERENCES faces(face),
        stage TEXT,status TEXT NOT NULL,visual_stage TEXT,previous_stage TEXT,flagged INTEGER NOT NULL,detail TEXT NOT NULL)""")
    # Older projections and developer fixtures only store asset and checksum.
    photo_columns = {col[1] for col in db.execute("PRAGMA table_info(photos)")}
    clock_conflicts = (
        camera_clock_conflicts(
            db.execute(
                "SELECT asset,path,checksum,make,model FROM photos WHERE model IS NOT NULL"
            ),
            captures,
            approved,
            disputed,
        )
        if {"make", "model"} <= photo_columns
        else {}
    )
    day_column = "p.day" if "day" in photo_columns else "m.day"
    rows = db.execute(f"""SELECT f.face,f.photo,f.person,f.box,p.checksum,j.input,j.outcome,r.card,{day_column}
        FROM faces f JOIN photos p ON p.asset=f.photo
        LEFT JOIN raw.photos m ON m.id=f.photo AND m.checksum=p.checksum
        LEFT JOIN raw.jobs j ON m.id=j.photo AND j.asset=f.face AND j.status IN ('complete','reused','withheld')
        LEFT JOIN raw.reviewed r ON m.id=r.photo ORDER BY f.photo,f.face""")
    counts, people = Counter(), defaultdict(Counter)
    for metric in (
        "changed_categories",
        "categories_withheld",
        "categories_added",
        "categories_reclassified",
        "flagged_conflicts",
        "derived",
        "evidence_unknown",
        "visual_only",
        "unchanged_categories",
        "refresh_changes",
    ):
        counts[metric] = 0
    delta = Counter()
    delta_photos = set()
    modified = set()
    scanned = set()
    checked = set()
    ranks = {name: i for i, (_, _, name) in enumerate(AGE_MAP)}
    for fid, asset, person, box, checksum, raw, out, card, day in rows:
        saved = json.loads(out or "{}")
        old_box = json.loads(raw or "{}").get("box", [])
        current_box = json.loads(box)
        if (
            len(old_box) != 4
            or len(current_box) != 4
            or any(abs(a - b) >= 0.00001 for a, b in zip(old_box, current_box))
        ):
            saved = {}
        old = saved.get("stage")
        visual = saved.get("visual_stage", old)
        prior = saved.get("age_tag") or {}
        previous = old if old in KNOWN_STAGES else None
        cap = captures.get(asset, {})
        if cap.get("checksum") != checksum:
            cap = {}
        elif cap and cap.get("reason") != "deferred":
            checked.add(asset)
        clock_evidence = cap
        owner_entry = approved.get(asset, {})
        reviewed = json.loads(card or "{}")
        depicted = any(
            (face.get("immich_face_id") or face.get("face_id")) == fid
            and face.get("depicted_in")
            for face in reviewed.get("faces", {}).values()
        )
        composite = (
            asset in composites
            or reviewed.get("media_type") in {"Collage", "Embedded photo"}
            or depicted
            or bool(cap.get("composite"))
        )
        reason = None
        if person in evidence and person not in years:
            reason = "birth_year_sources_disagree"
        elif asset in disputed:
            reason = "owner_disputed_capture"
        elif owner_entry.get("confirmed_capture_date"):
            cap = {
                "date": owner_entry["confirmed_capture_date"],
                "source": "owner confirmed capture",
                "semantic_kind": "capture",
                "reliability": "confirmed",
            }
        elif asset in clock_conflicts:
            reason = "camera_sequence_conflicts_with_reviewed_dates"
        elif cap.get("reliability") == "conflict":
            reason = "capture_sources_disagree"
        elif (
            not cap.get("date")
            and prior.get("profile") == "reviewed-photo-age-v1"
            and prior.get("source_checksum") == checksum
        ):
            cap = prior["provenance"]["capture"]
        if cap.get("version"):
            cap = {**cap, "evidence_ref": cap["version"]}
        tag = effective_tag(
            visual, years.get(person), cap or None, day, composite, reason
        )
        if asset in clock_conflicts:
            tag["provenance"]["camera_sequence_conflict"] = clock_conflicts[asset]
        if not reason and not composite:
            relation = relative_review(saved, identities, years, asset, checksum)
            if (
                relation
                and relation.get("person_id") == person
                and not years.get(person)
            ):
                provenance = relation["provenance"]
                reference_face = provenance["reference_face"]
                ref_depicted = any(
                    (face.get("immich_face_id") or face.get("face_id"))
                    == reference_face
                    and face.get("depicted_in")
                    for face in reviewed.get("faces", {}).values()
                )
                year = years[provenance["reference_person"]]
                tag = effective_tag(visual, year, cap or None, day, ref_depicted)
                tag["age_turned"] = None
                tag["basis"] = "owner confirmed same age as reference in this photo"
                tag["provenance"].update(
                    birth_year=None,
                    reference_birth_year=year,
                    reference_face=reference_face,
                    reference_person=provenance["reference_person"],
                )
        if (
            not composite
            and type(owner_entry.get("age")) is int
            and subjects.get(asset) == person
            and person
            and multiplicity[(asset, person)] == 1
        ):
            exact = owner_entry["age"]
            if tag["status"] == "conflict" or (
                tag["status"] == "derived"
                and tag["effective_stage"] != stage_for_age(exact)
            ):
                tag["other_age_evidence_conflict"] = True
            tag.update(
                status="derived",
                effective_stage=stage_for_age(exact),
                basis="owner confirmed age in this photo",
                age_turned=None,
                reviewed_age=exact,
            )
            tag["visual_disagreement"] = (
                visual in KNOWN_STAGES and visual != tag["effective_stage"]
            )
        confirmed = owner_entry.get("confirmed_capture_date")
        if (
            confirmed
            and not composite
            and (
                clock_evidence.get("reliability") == "conflict"
                or (
                    clock_evidence.get("reliability") == "corroborated"
                    and clock_evidence.get("date") != confirmed
                )
            )
        ):
            tag["capture_evidence_conflict"] = True
            tag["provenance"]["other_capture_evidence"] = clock_evidence
            tag["reasons"].append("camera_or_takeout_disagrees_with_owner_capture")
        provenance = tag["provenance"]
        if person in years:
            provenance["birth_source"] = (
                "owner confirmed"
                if person in facts["years"]
                else "Immich person birth date"
            )
        if cap.get("reason") and tag["status"] in {"conflict", "unknown"}:
            tag["reasons"].append(cap["reason"])
        stage = tag["effective_stage"]
        flagged = bool(
            tag["status"] == "conflict"
            or tag["recorded_date_conflict"]
            or tag["visual_disagreement"]
            or tag.get("other_age_evidence_conflict")
            or tag.get("capture_evidence_conflict")
        )
        payload = json.dumps(tag, ensure_ascii=False, separators=(",", ":"))
        db.execute(
            "INSERT INTO face_age_tags VALUES(?,?,?,?,?,?,?)",
            (fid, stage, tag["status"], visual, previous, int(flagged), payload),
        )
        scanned.add(asset)
        counts["scanned_faces"] += 1
        counts[
            "derived"
            if tag["status"] == "derived"
            else "visual_only"
            if tag["status"] == "visual_only"
            else "evidence_unknown"
        ] += 1
        counts["flagged_conflicts"] += int(flagged)
        group = people[person or "unassigned"]
        group["faces"] += 1
        group["status_" + tag["status"]] += 1
        group["stage_" + str(stage)] += 1
        published = previous_tags.get(fid, previous)
        if stage != published:
            counts["refresh_changes"] += 1
            delta_photos.add(asset)
            delta[
                "categories_withheld"
                if stage is None
                else "categories_added"
                if published is None
                else "categories_reclassified"
            ] += 1
        if stage != previous:
            modified.add(asset)
            counts["changed_categories"] += 1
            counts[
                "categories_withheld"
                if stage is None
                else "categories_added"
                if previous is None
                else "categories_reclassified"
            ] += 1
            group["changed_categories"] += 1
        else:
            counts["unchanged_categories"] += 1
        if tag["status"] == "derived" and visual in ranks:
            direction = (
                "underestimated"
                if ranks[visual] < ranks[stage]
                else "overestimated"
                if ranks[visual] > ranks[stage]
                else "matched"
            )
            group[direction] += 1
    counts.update(affected_photos=len(modified), photos_with_faces=len(scanned))
    counts["capture_assets_checked"] = len(checked)
    counts["capture_assets_pending"] = len(scanned - checked)
    counts["library_photos"] = db.execute("SELECT count(*) FROM photos").fetchone()[0]
    counts["elapsed_seconds"] = round(time.monotonic() - start, 3)
    counts["observed"] = time.time()
    return {
        **counts,
        "people": dict(people),
        "inference_calls": 0,
        "refresh_delta": {
            **{
                k: delta[k]
                for k in (
                    "categories_added",
                    "categories_reclassified",
                    "categories_withheld",
                )
            },
            "affected_photos": len(delta_photos),
            "changed_categories": counts["refresh_changes"],
            "unchanged_categories": counts["scanned_faces"] - counts["refresh_changes"],
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--birth", action="append", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    bind_births(args.root, args.birth)
