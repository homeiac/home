"""Audit saved face/action integration without inference or private text output."""

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time

from caption_participants import candidate_phrases


def audit(root: Path) -> dict:
    counts = Counter()
    with closing(
        sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute("BEGIN")
        for face, photo, person, name, raw, status, outcome in db.execute(
            "SELECT asset,photo,person,name,input,status,outcome FROM jobs"
        ):
            source, value = json.loads(raw), json.loads(outcome or "{}")
            counts["faces"] += 1
            counts["status_" + status] += 1
            counts["faces_with_geometry"] += bool(source.get("box"))
            counts["named_faces"] += bool(name)
            counts["person_linked_faces"] += bool(person)
            counts["saved_actions"] += bool(value.get("verb") and value.get("action"))
            counts["saved_actions_with_person_mentions"] += bool(
                candidate_phrases([value.get("action") or ""])
            )
        counts["photos"] = db.execute("SELECT count(*) FROM photos").fetchone()[0]
    return dict(counts)


def audit_cards(root: Path) -> dict:
    from library_review import photo_card
    from library_links import validate_card

    counts = Counter()
    with closing(
        sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        db.execute(
            "ATTACH DATABASE ? AS source",
            ((root / "reader-identity.sqlite3").as_uri() + "?mode=ro",),
        )
        db.execute("BEGIN")
        rows = db.execute("""SELECT p.id,p.path,p.day,p.tags,r.card FROM photos p
            LEFT JOIN reviewed r ON r.photo=p.id JOIN source.photos s ON s.asset=p.id AND s.checksum=p.checksum""")
        for row in rows:
            identity = {
                fid: dict(person=person, name=name, box=json.loads(box))
                for fid, person, name, box in db.execute(
                    "SELECT face,person,name,box FROM source.faces WHERE photo=?",
                    (row[0],),
                )
            }
            folder = root / "reader-participants" / row[0]
            decisions = (
                {
                    p.stem: json.loads(p.read_text())
                    for p in folder.glob("*.json")
                    if p.stat().st_size < 65536
                }
                if folder.is_dir()
                else {}
            )
            checksum = db.execute(
                "SELECT checksum FROM photos WHERE id=?", (row[0],)
            ).fetchone()[0]
            card = photo_card(db, row, identity, decisions, checksum)
            coverage = validate_card(card)
            counts["photos"] += 1
            counts["native_faces"] += sum(
                f["face_namespace"] == "immich" or bool(f.get("immich_face_id"))
                for f in card["faces"].values()
            )
            counts["action_spans"] += coverage["actions"]
            counts["unresolved_participant_observations"] += sum(
                bool(c.get("unresolved_participants")) for c in card["individual"]
            )
    return dict(counts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("--cards", action="store_true")
    ap.add_argument("--examples", action="store_true")
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    if args.examples:
        with closing(
            sqlite3.connect(
                (args.root / "library.sqlite3").as_uri() + "?mode=ro", uri=True
            )
        ) as db:
            print(
                json.dumps(
                    {
                        "reviewed": db.execute(
                            "SELECT photo FROM reviewed ORDER BY photo LIMIT 1"
                        ).fetchone(),
                        "reused": db.execute(
                            "SELECT photo FROM jobs WHERE status='reused' AND json_extract(outcome,'$.parts') IS NOT NULL LIMIT 1"
                        ).fetchone(),
                    }
                )
            )
    else:
        result = audit_cards(args.root) if args.cards else audit(args.root)
        result["observed"] = time.time()
        if args.output:
            args.output.write_text(json.dumps(result, indent=2))
            args.output.chmod(0o600)
        print(json.dumps(result))
