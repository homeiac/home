"""Query private saved per-face life stages/actions or a shared whole-photo action."""

import argparse
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from group_activity import FORMS, PROFILE, source_key


def find(root, *, people, person, stage, action, shared, limit):
    if people < 1 or limit < 1 or shared and (people < 2 or stage):
        raise ValueError(
            "Shared actions require at least two faces; stage is a per-person filter"
        )
    verb = FORMS.get(action, (action,))[0]
    with closing(
        sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute(
            "ATTACH DATABASE ? AS i",
            ((root / "reader-identity.sqlite3").as_uri() + "?mode=ro",),
        )
        if shared:
            db.execute(
                "ATTACH DATABASE ? AS g",
                ((root / "group-queue.sqlite3").as_uri() + "?mode=ro",),
            )
        db.execute("BEGIN")
        owner, library, stamp = db.execute(
            "SELECT owner,library,observed FROM i.metadata"
        ).fetchone()
        if not 0 <= time.time() - stamp < 900 or db.execute(
            "SELECT owner,library FROM scope"
        ).fetchone() != (owner, library):
            raise ValueError("Refresh current identity before querying")
        sql = """SELECT p.id,p.checksum,f.face,f.name,f.box,j.input,j.outcome,age.stage,age.status
        FROM photos p JOIN i.photos s ON s.asset=p.id AND s.checksum=p.checksum
        JOIN i.faces f ON f.photo=p.id LEFT JOIN i.face_age_tags age ON age.face=f.face LEFT JOIN jobs j ON j.asset=f.face AND j.photo=p.id
        WHERE (?='' OR f.name=? COLLATE NOCASE) AND (SELECT count(*) FROM i.faces x WHERE x.photo=p.id)=?"""
        params = [person, person, people]
        if shared:
            sql += " AND p.id IN (SELECT asset FROM g.jobs WHERE status IN ('complete','reused'))"
        else:
            sql += " AND j.status IN ('complete','reused') AND json_extract(j.outcome,'$.verb')=?"
            params.append(verb)
        sql += " ORDER BY p.id,f.face"
        results = []
        seen = set()
        for (
            asset,
            checksum,
            fid,
            name,
            rawbox,
            rawjob,
            rawout,
            effective,
            age_status,
        ) in db.execute(sql, params):
            if asset in seen:
                continue
            if shared:
                rows = db.execute(
                    "SELECT face,name,box FROM i.faces WHERE photo=? ORDER BY face",
                    (asset,),
                ).fetchall()
                boxes = {f: json.loads(b) for f, _, b in rows}
                path = root / "reader-group-activity" / (asset + ".json")
                if not path.is_file():
                    continue
                record = json.loads(path.read_text())
                if (
                    record.get("profile") != PROFILE
                    or record.get("input_hash") != source_key(asset, checksum, boxes)
                    or set(record["people"]) != set(boxes)
                ):
                    continue
                common = set.intersection(
                    *[
                        {
                            tuple(
                                sorted(
                                    (t["preposition"], t["face"])
                                    for t in entry["targets"]
                                )
                            )
                            for entry in record["people"][f]
                            if entry["action"] == action
                        }
                        for f in boxes
                    ]
                )
                if not common:
                    continue
                details = {
                    "people": [
                        {"name": n or "Unnamed person", "face_id": f}
                        for f, n, _ in rows
                    ],
                    "shared_action": action,
                }
            else:
                old = json.loads(rawjob)
                current_box = json.loads(rawbox)
                if (
                    len(old["box"]) != 4
                    or len(current_box) != 4
                    or any(
                        abs(a - b) >= 0.00001 for a, b in zip(old["box"], current_box)
                    )
                ):
                    continue
                out = json.loads(rawout)
                if stage and effective != stage:
                    continue
                details = {
                    "person": name or "Unnamed person",
                    "face_id": fid,
                    "life_stage": effective,
                    "age_basis": age_status,
                    "action": out["action"],
                }
            seen.add(asset)
            results.append(
                dict(
                    asset=asset,
                    **details,
                    review="http://127.0.0.1:19482/?asset=" + asset,
                )
            )
            if len(results) == limit:
                break
        return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--root",
        type=Path,
        default=Path.home()
        / "Library/Application Support/photo-memory-acceptance/library-enrichment",
    )
    p.add_argument(
        "--people",
        type=int,
        required=True,
        help="Exact count of current native face detections",
    )
    p.add_argument("--person", default="")
    p.add_argument("--stage", default="")
    p.add_argument(
        "--action",
        required=True,
        help="Saved verb; use its -ing form for shared actions",
    )
    p.add_argument("--shared", action="store_true")
    p.add_argument("--limit", type=int, default=3)
    print(json.dumps(find(**vars(p.parse_args())), indent=2))
