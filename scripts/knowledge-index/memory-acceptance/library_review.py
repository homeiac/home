"""Page the private library checkpoint and reuse the album's face/action/OCR renderer."""

import argparse
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

from age_rules import AGE_MAP, KNOWN_STAGES
from library_backfill import HERE
from library_links import (
    action_spans,
    link_extra_actions,
    link_participants,
    participant_key,
    parts_spans,
    unresolved_mentions,
    validate_card,
)
from openlabel_album import ocr_regions, stable_id
from review_openlabel import atomic_page, render_review

PAGE_SIZE = 24


def photo_card(db, row, identity=None, decisions=None, checksum=None):
    asset, path, day, tags, reviewed = row
    thumb = "https://photos.app.home.panderosystems.com/api/thumbnail?" + urlencode(
        {"path": path}
    )
    result = (
        json.loads(reviewed)
        if reviewed
        else {
            "asset": asset,
            "date": day or "Unknown",
            "width": 1,
            "height": 1,
            "faces": {},
            "claims": [],
            "individual": [],
            "mentions": [],
            "media_type": "Photo",
            "original": "https://immich.app.home.panderosystems.com/photos/" + asset,
        }
    )
    result.update(
        image=thumb, ocr=ocr_regions({"tags": json.loads(tags)}), library=True
    )
    faces = list(
        db.execute(
            "SELECT asset,person,name,input,status,outcome FROM jobs WHERE photo=? ORDER BY asset",
            (asset,),
        )
    )
    if identity is not None:
        valid = {}
        for fid, person, name, raw, state, value in faces:
            saved = json.loads(raw)
            now = identity.get(fid)
            if (
                now
                and (checksum is None or
                     (saved.get("checksum") == checksum and saved.get("path") == path
                      and saved.get("photo") == asset and saved.get("id") == fid))
                and len(saved["box"]) == len(now["box"]) == 4
                and all(abs(a - b) < 0.00001 for a, b in zip(saved["box"], now["box"]))
            ):
                valid[fid] = (fid, now["person"], now["name"], raw, state, value)
        faces = list(valid.values())
        if reviewed and any(
            (
                f.get("immich_face_id")
                or (f["face_id"] if f["face_namespace"] == "immich" else None)
            )
            not in valid
            for f in result["faces"].values()
            if f.get("immich_face_id") or f["face_namespace"] == "immich"
        ):
            return photo_card(
                db, (asset, path, day, tags, None), identity, decisions, checksum
            )
    # Register every face before resolving saved multi-person placeholders.
    for fid, person, name, raw, state, value in faces:
        uid = stable_id(asset, "immich", fid)
        # Reviewed cards can use a local ID for an independently verified alternate face.
        if reviewed:
            uid = next(
                (
                    k
                    for k, f in result["faces"].items()
                    if f.get("immich_face_id") == fid
                ),
                uid,
            )
        x, y, right, bottom = [max(0, min(1, v)) for v in json.loads(raw)["box"]]
        face = result["faces"].setdefault(
            uid,
            {
                "face_namespace": "immich",
                "face_id": fid,
                "box": [
                    (x + right) / 2 * result["width"],
                    (y + bottom) / 2 * result["height"],
                    (right - x) * result["width"],
                    (bottom - y) * result["height"],
                ],
            },
        )
        face.update(
            name=name or "Unnamed person", unnamed=not bool(name), person_id=person
        )
    mapping = {
        f.get("immich_face_id") or f["face_id"]: uid
        for uid, f in result["faces"].items()
        if f.get("immich_face_id") or f["face_namespace"] == "immich"
    }
    covered = {
        c["subject"]
        for c in result["claims"] + result["individual"]
        if any("verb" in span for span in c["spans"])
    }
    for fid, person, name, raw, state, value in faces:
        value = json.loads(value or "{}")
        uid = mapping[fid]
        spans = [{"face": uid}]
        stage = value.get("stage") if identity is None else None
        if stage:
            spans.append({"text": " · " + stage.replace("_", " ")})
        if uid in covered:
            if stage:
                result["faces"][uid]["stage"] = stage
            continue
        if value.get("verb") and (linked := action_spans(asset, uid, value)):
            spans.extend([{"text": " · "}, *linked])
        elif value.get("parts"):
            # Reuse stored subject placeholders so a later name edit changes the reading.
            words = parts_spans(asset, value["parts"], mapping)
            spans = (
                [*words, {"text": " · " + stage.replace("_", " ")}] if stage else words
            )
        elif not reviewed or not value.get("reviewed_action"):
            spans.append(
                {
                    "text": " · "
                    + (
                        {"pending": "Queued", "running": "Processing"}.get(state)
                        or value.get("reason", "Action unclear")
                    )
                }
            )
        if not reviewed or len(spans) > 1:
            missing = unresolved_mentions(value)
            decision = (decisions or {}).get(fid)
            if (
                identity is not None
                and checksum
                and decision
                and decision.get("input_hash")
                == participant_key(
                    asset, fid, value.get("action") or "", checksum, identity
                )
            ):
                valid_decision = all(
                    ref.get("namespace") == "immich"
                    and ref.get("face_id") in identity
                    and ref.get("box") == identity[ref["face_id"]]["box"]
                    for mention in decision.get("mentions", [])
                    for ref in mention.get("faces", [])
                )
                if valid_decision:
                    extras = [
                        span
                        for span in decision.get("additional_actions", [])
                        if span.get("actor_face_id") == fid
                        and (value.get("action") or "")[span["start"] : span["end"]]
                        == span["words"]
                    ]
                    spans = link_extra_actions(asset, uid, spans, extras)
                    boxes = None
                    if (
                        result.get("media_type") == "Photo"
                        and result.get("date_status") != "composite"
                        and not any(
                            f.get("depicted_in") for f in result["faces"].values()
                        )
                    ):
                        # Include every detection, even if it has no legacy job yet.
                        boxes = {
                            mapping.get(k, stable_id(asset, "immich", k)): v["box"]
                            for k, v in identity.items()
                        }
                    spans, missing = link_participants(
                        spans, decision, mapping, boxes=boxes
                    )
            result["individual"].append(
                {"subject": uid, "spans": spans, "unresolved_participants": missing}
            )
    if identity is not None:
        for fid, native in identity.items():
            if fid in mapping:
                continue
            x, y, right, bottom = native["box"]
            uid = stable_id(asset, "immich", fid)
            result["faces"][uid] = {
                "face_namespace": "immich",
                "face_id": fid,
                "person_id": native["person"],
                "name": native["name"] or "Unnamed person",
                "unnamed": not bool(native["name"]),
                "box": [
                    (x + right) / 2 * result["width"],
                    (y + bottom) / 2 * result["height"],
                    (right - x) * result["width"],
                    (bottom - y) * result["height"],
                ],
                "action_withheld": "Saved observation unavailable for this current detection.",
            }
    if identity is not None:
        for fid, native in identity.items():
            uid = mapping.get(fid, stable_id(asset, "immich", fid))
            if native.get("age_tag"):
                tag = native["age_tag"]
                result["faces"][uid].update(
                    age_tag=tag, stage=tag.get("effective_stage")
                )
                if reviewed:
                    # Legacy age suffixes are separate spans; keep every linked action.
                    labels = {" · " + stage.replace("_", " ") for stage in KNOWN_STAGES}
                    for claim in result["claims"] + result["individual"]:
                        if claim["subject"] == uid:
                            claim["spans"] = [
                                span
                                for span in claim["spans"]
                                if span.get("text") not in labels
                            ]
    validate_card(result)
    return result


def page(db, query, *, current=False, root=None):
    q = query.get("q", [""])[0].strip()[:200]
    view = query.get("view", ["results"])[0]
    clauses = {
        "ocr": "p.region_count>0",
        "faces": "EXISTS (SELECT 1 FROM jobs j WHERE j.photo=p.id)",
        "results": "EXISTS (SELECT 1 FROM jobs j WHERE j.photo=p.id AND j.status='complete')",
        "all": "1",
    }
    has_age = (
        current
        and db.execute(
            "SELECT 1 FROM source.sqlite_master WHERE name='face_age_tags'"
        ).fetchone()
    )
    if has_age:
        clauses.update({"age-conflicts": "1", "age-derived": "1"})
    stage = query.get("stage", [""])[0] if view == "age-derived" else ""
    if stage and stage not in KNOWN_STAGES:
        raise ValueError("Unknown life stage")
    if view not in clauses:
        view = "ocr"
    try:
        number = max(1, int(query.get("page", ["1"])[0]))
    except ValueError:
        number = 1
    where = clauses[view]
    values = []
    asset = query.get("asset", [""])[0]
    if asset:
        asset = str(UUID(asset))
        where = "p.id=?"
        values.append(asset)
    if current:
        where += " AND EXISTS (SELECT 1 FROM source.photos s WHERE s.asset=p.id AND s.checksum=p.checksum)"
    if has_age and view in {"age-conflicts", "age-derived"}:
        filters = [
            "f.photo=p.id",
            "a.flagged=1" if view == "age-conflicts" else "a.status='derived'",
        ]
        if q:
            filters.append("f.name=? COLLATE NOCASE")
            values.append(q)
        if stage:
            filters.append("a.stage=?")
            values.append(stage)
        where += (
            " AND EXISTS (SELECT 1 FROM source.faces f JOIN source.face_age_tags a ON a.face=f.face WHERE "
            + " AND ".join(filters)
            + ")"
        )
    elif q:
        where += " AND (p.id IN (SELECT photo FROM words WHERE words MATCH ?)"
        values.append(
            " AND ".join('"' + word.replace('"', '""') + '"' for word in q.split())
        )
        if current:
            where += " OR p.id IN (SELECT photo FROM source.faces WHERE name LIKE ? ESCAPE '\\')"
            values.append(
                "%"
                + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                + "%"
            )
        where += ")"
    count = db.execute(
        "SELECT count(*) FROM photos p WHERE " + where, values
    ).fetchone()[0]
    pages = max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE)
    number = min(number, pages)
    rows = db.execute(
        """SELECT p.id,p.path,p.day,p.tags,r.card FROM photos p LEFT JOIN reviewed r ON r.photo=p.id WHERE """
        + where
        + " ORDER BY p.day DESC,p.id LIMIT ? OFFSET ?",
        [*values, PAGE_SIZE, (number - 1) * PAGE_SIZE],
    )
    cards = []
    for row in rows:
        identity = None
        if current:
            identity = {
                fid: {
                    "person": person,
                    "name": name,
                    "box": json.loads(box),
                    "age_tag": json.loads(detail) if detail else None,
                }
                for fid, person, name, box, detail in db.execute(
                    """SELECT f.face,f.person,f.name,f.box,a.detail FROM source.faces f
                    LEFT JOIN source.face_age_tags a ON a.face=f.face WHERE f.photo=?"""
                    if has_age
                    else "SELECT face,person,name,box,NULL FROM source.faces WHERE photo=?",
                    (row[0],),
                )
            }
        decisions, checksum = {}, None
        if root is not None and current:
            folder = root / "reader-participants" / row[0]
            if folder.is_dir():
                for path in folder.glob("*.json"):
                    if path.stat().st_size < 65536:
                        decisions[path.stem] = json.loads(path.read_text())
            checksum = db.execute(
                "SELECT checksum FROM photos WHERE id=?", (row[0],)
            ).fetchone()[0]
        card = photo_card(db, row, identity, decisions, checksum)
        if current and root is not None:
            from group_activity import project

            group = root / "reader-group-activity" / (row[0] + ".json")
            if group.is_file():
                decision = json.loads(group.read_text())
                if decision.get("route_profile"):
                    from action_evidence import plan_for_asset
                    plan = plan_for_asset(root, row[0], db=db)
                    if (not plan or decision.get("evidence_hash") != plan["evidence_hash"]
                            or decision.get("dependency_marker") != plan["dependency_marker"]):
                        # A stale routed view can contain superseded actor or target decisions.
                        # Current per-face captions remain available independently.
                        decision = {}
                if decision:
                    project(
                        card, decision, checksum, identity,
                        json.loads(row[4]) if row[4] else None,
                    )
        if current and root is not None and (root / "reader-geometry.json").is_file():
            if asset:
                from reader_geometry import attach
                attach(card, root, db.execute("SELECT owner,library FROM scope").fetchone(), checksum, identity, row[1])
            else:
                card["geometry_detail"] = "/?asset=" + row[0]
        cards.append(card)
    template = (
        (HERE / "openlabel_review.html")
        .read_text()
        .replace("SHARED_CARD_STYLES", (HERE / "album_card_links.css").read_text())
    )
    template = template.replace(
        "ALBUM_CARD_RENDERER", (HERE / "album_cards.js").read_text()
    )
    html = render_review(
        template,
        cards,
        "Photo library",
        f"{count:,} photos · Page {number:,} of {pages:,}",
    )
    labels = {
        "ocr": "With image text",
        "results": "Saved face and action results",
        "faces": "With faces",
        "all": "All photos",
    }
    if has_age:
        labels["age-conflicts"] = "Flagged age tags"
        labels["age-derived"] = "Ages supported by dates or review"
    options = "".join(
        f'<option value="{k}" {"selected" if k == view else ""}>{label}</option>'
        for k, label in labels.items()
    )
    stage_control = ""
    if view == "age-derived":
        choices = '<option value="">Any stage</option>' + "".join(
            f'<option value="{key}" {"selected" if key == stage else ""}>{key.replace("_", " ")}</option>'
            for _, _, key in AGE_MAP
        )
        stage_control = (
            f'<label>Life stage <select name="stage">{choices}</select></label> '
        )
    controls = f'<p>Select a name to highlight its face. Select an action to highlight its actor. Life stages use birth and capture evidence when available. Visual estimates and conflicts are labeled. Other-person references remain unlinked unless verified.</p><form><label>Show <select name="view">{options}</select></label> <label>Image text or name <input name="q" value="{escape(q, quote=True)}"></label> {stage_control}<button>Search</button></form>'
    if root is not None and (root / "participant-progress.json").is_file():
        progress = json.loads((root / "participant-progress.json").read_text())
        controls = (
            f"<p>Additional-person linking: {int(progress.get('photos_scanned', 0)):,} / "
            f"{int(progress.get('total_photos', 0)):,} photos scanned; "
            f"{int(progress.get('linked_mentions', 0)):,} references linked; "
            f"{int(progress.get('unresolved_mentions', 0)):,} unresolved. Known actor links are already available.</p>"
        ) + controls
    for label, n in (("Previous", number - 1), ("Next", number + 1)):
        if 1 <= n <= pages:
            controls += (
                ' <a href="?'
                + escape(
                    urlencode(
                        {
                            "view": view,
                            "q": q,
                            "page": n,
                            **({"stage": stage} if stage else {}),
                        }
                    ),
                    quote=True,
                )
                + '">'
                + label
                + "</a>"
            )
    return html.replace(
        '<a id="catalogue-link"', controls + '<a id="catalogue-link"', 1
    )


def serve(root, port):
    address = f"127.0.0.1:{port}"
    # A local private file grants access to this user's catalogue; never put the key in a URL.
    keyfile = root / "reader.key"
    if not keyfile.exists():
        atomic_page(keyfile, secrets.token_urlsafe(32))
    key = keyfile.read_text()
    launcher = f"""<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer"><title>Open private photo library</title>
<form method="post" action="http://{address}/open"><input type="hidden" name="access" value="{escape(key)}"><input type="hidden" name="destination" value=""><button>Open private photo library</button></form>
<script>document.forms[0].elements.destination.value=location.hash.slice(1);document.forms[0].submit()</script>"""
    atomic_page(root / "Photo library.html", launcher)

    class Reader(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.headers.get("Host") != address or self.path != "/open":
                return self.send_error(404)
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return self.send_error(400)
            if not 0 < length < 512:
                return self.send_error(400)
            form = parse_qs(self.rfile.read(length).decode("ascii", errors="replace"))
            given = form.get("access", [""])[0]
            if not secrets.compare_digest(given.encode(), key.encode()):
                return self.send_error(403)
            destination = parse_qs(form.get("destination", [""])[0])
            try:
                target = (
                    "/?asset=" + str(UUID(destination["asset"][0]))
                    if destination.get("asset")
                    else "/?view=results"
                )
            except (ValueError, AttributeError):
                return self.send_error(400)
            self.send_response(303)
            self.send_header(
                "Set-Cookie", f"library={key}; HttpOnly; SameSite=Lax; Path=/"
            )
            self.send_header("Location", target)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

        def do_GET(self):
            url = urlsplit(self.path)
            if self.headers.get("Host") != address or url.path != "/":
                return self.send_error(404)
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get("library")
            if not cookie or not secrets.compare_digest(
                cookie.value.encode(), key.encode()
            ):
                return self.send_error(403)
            projection = root / "reader-identity.sqlite3"
            if not projection.is_file():
                return self.send_error(
                    503, "Refresh the private identity inventory before viewing results"
                )
            with closing(
                sqlite3.connect(
                    (root / "library.sqlite3").as_uri() + "?mode=ro", uri=True
                )
            ) as db:
                db.execute(
                    "ATTACH DATABASE ? AS source", (projection.as_uri() + "?mode=ro",)
                )
                db.execute("BEGIN")
                owner, library, observed = db.execute(
                    "SELECT owner,library,observed FROM source.metadata"
                ).fetchone()
                if time.time() - observed > 900 or db.execute(
                    "SELECT owner,library FROM scope"
                ).fetchone() != (owner, library):
                    return self.send_error(
                        503, "Identity inventory is stale or outside the reader scope"
                    )
                try:
                    content = page(
                        db, parse_qs(url.query), current=True, root=root
                    ).encode()
                except ValueError:
                    return self.send_error(400, "Invalid photo link")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    ThreadingHTTPServer(("127.0.0.1", port), Reader).serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("--port", type=int, default=19482)
    args = ap.parse_args()
    os.umask(0o077)
    serve(args.root.resolve(), args.port)
