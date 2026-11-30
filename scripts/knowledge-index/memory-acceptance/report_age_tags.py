"""Count published age-category transitions, optionally for one current person."""

import argparse
import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from age_rules import AGE_MAP


def report(root: Path, person: str = "") -> dict:
    with closing(
        sqlite3.connect(
            (root / "reader-identity.sqlite3").as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        db.execute("BEGIN")
        observed = db.execute("SELECT observed FROM metadata").fetchone()[0]
        if not 0 <= time.time() - observed < 900:
            raise ValueError("Refresh the identity and age snapshot before querying")
        match = " FROM faces f LEFT JOIN face_age_tags a ON a.face=f.face WHERE (?='' OR f.name=? COLLATE NOCASE)"
        args = (person, person)
        counts = db.execute(
            """SELECT count(*),count(distinct photo),count(a.face),
                sum(a.stage IS NOT a.previous_stage),
                count(distinct CASE WHEN a.stage IS NOT a.previous_stage THEN photo END),
                sum(a.stage IS NULL AND a.previous_stage IS NOT NULL),
                sum(a.stage IS NOT NULL AND a.previous_stage IS NULL),
                sum(a.stage IS NOT NULL AND a.previous_stage IS NOT NULL AND a.stage<>a.previous_stage),
                sum(a.flagged)"""
            + match,
            args,
        ).fetchone()
        fields = (
            "faces",
            "photos_with_faces",
            "tags",
            "changed_categories",
            "affected_photos",
            "categories_withheld",
            "categories_added",
            "categories_reclassified",
            "flagged_conflicts",
        )
        result = dict(zip(fields, (n or 0 for n in counts), strict=True))
        if result["tags"] != result["faces"]:
            raise ValueError("Published age tags do not cover current detections")
        result["status"] = dict(
            db.execute("SELECT a.status,count(*)" + match + " GROUP BY a.status", args)
        )
        result["effective_stages"] = dict(
            db.execute(
                "SELECT coalesce(a.stage,'unknown'),count(*)"
                + match
                + " GROUP BY a.stage",
                args,
            )
        )
        result["assigned_categories"] = dict(
            db.execute(
                "SELECT a.stage,count(*)"
                + match
                + " AND a.status='derived' GROUP BY a.stage",
                args,
            )
        )
        result["category_changes"] = [
            {"before": before, "after": after, "faces": n, "photos": photos}
            for before, after, n, photos in db.execute(
                "SELECT a.previous_stage,a.stage,count(*),count(distinct f.photo)"
                + match
                + " AND a.previous_stage IS NOT a.stage GROUP BY a.previous_stage,a.stage"
                + " ORDER BY count(*) DESC,a.previous_stage,a.stage",
                args,
            )
        ]
        ranks = {stage: i for i, (_, _, stage) in enumerate(AGE_MAP)}
        directions = {"underestimated": 0, "overestimated": 0, "matched": 0}
        for visual, stage, n in db.execute(
            "SELECT a.visual_stage,a.stage,count(*)"
            + match
            + " AND a.status='derived' GROUP BY a.visual_stage,a.stage",
            args,
        ):
            if visual in ranks and stage in ranks:
                key = (
                    "underestimated"
                    if ranks[visual] < ranks[stage]
                    else "overestimated"
                    if ranks[visual] > ranks[stage]
                    else "matched"
                )
                directions[key] += n
        result["comparable_visual_estimates"] = directions
        digest = hashlib.sha256()
        for row in db.execute(
            "SELECT f.face,f.person,f.photo,f.box,a.detail"
            + match
            + " ORDER BY f.face",
            args,
        ):
            digest.update(json.dumps(row, separators=(",", ":")).encode())
            digest.update(b"\n")
        result["output_sha256"] = digest.hexdigest()
        result["observed"] = observed
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.home()
        / "Library/Application Support/photo-memory-acceptance/library-enrichment",
    )
    parser.add_argument("--person", default="")
    print(json.dumps(report(**vars(parser.parse_args())), indent=2))
