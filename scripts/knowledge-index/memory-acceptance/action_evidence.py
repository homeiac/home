"""Plan per-occurrence action work from current, source-bound saved evidence."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from caption_participants import PEOPLE
from group_activity import FORMS, predicate, reviewed_observations, source_key
from library_links import GERUNDS

ROUTE = "saved-face-action-v1"
ACTIONS = {text: name for name, forms in FORMS.items() for text in (*forms, name)}
ACTIONS.update({verb: gerund for gerund, verb in GERUNDS.items()})
RELATIONAL = re.compile(r"\b(?:him|her|them|each other|one another)\b", re.IGNORECASE)


def digest(payload):
    return hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode()
    ).hexdigest()


def _action(span):
    """Only use positively attributed literal predicates, never guess a passive actor."""
    return ACTIONS.get(span["verb"].lower())


def _targets(spans, index, inverse):
    """Keep native role and literal preposition. Referenced people alone do not imply contact."""
    span = spans[index]
    others = [(role, uid) for role, uid in span["roles"].items() if role != "actor"]
    others += [(p["role"], p["face"]) for p in span.get("participants", ())]
    targets = []
    for role, uid in others:
        if uid not in inverse or uid == span["roles"].get("actor"):
            continue
        tail = ""
        prep = None
        for other in spans[index + 1 :]:
            if "verb" in other:
                break
            if "text" in other:
                tail += other["text"]
            if other.get("face") == uid:
                match = re.fullmatch(
                    r"\s*(?:(next to|beside|behind|at|for|to|with|toward|on|between)\s*)?",
                    tail,
                    re.IGNORECASE,
                )
                if match:
                    prep = (match.group(1) or "").lower()
                break
        if (
            prep is None
            and role in {"held_person", "recipient"}
            and _action(span) in {"holding", "hugging", "kissing"}
        ):
            prep = ""
        targets.append({"role": role, "face": inverse[uid], "preposition": prep})
    return targets


DIRECTED = {
    "holding",
    "hugging",
    "kissing",
    "watching",
    "clapping",
    "singing",
    "speaking",
    "looking",
    "leaning",
    "listening",
    "standing",
    "sitting",
}
NEGATIVE = re.compile(
    r"\b(?:not|never|without|possibly|perhaps|maybe|appears|seems|might|may|could|if|pretends?)\b|n['’]t\b",
    re.IGNORECASE,
)
FORM_PATTERN = "|".join(
    re.escape(v)
    for v in sorted(ACTIONS, key=len, reverse=True)
    if v != "wrist_above_shoulder"
)
SENTENCE = re.compile(
    r"^(?P<subject>.+?)\s+(?:is\s+)?(?P<verb>" + FORM_PATTERN + r")\b(?P<rest>.*)$",
    re.IGNORECASE,
)
OBJECT = re.compile(
    r"^(?:(?:a|an|the|his|her|their) )?(?:[a-z]+ ){0,2}(?:cup|camera|bag|ball|instrument|guitar|microphone|book|phone|umbrella|bat|racket|bike|bicycle|diploma|plate|glass|bottle|toy)$",
    re.IGNORECASE,
)
PREP = re.compile(
    r"^(?:(next to|beside|behind|at|for|to|with|toward|on|against)\s+)?(.*)$",
    re.IGNORECASE,
)


def scene_evidence(descriptions, identity, people, claims, gaps, held):
    """Ground complete literal clauses with unique native names. Unbound people remain gaps."""
    names = {}
    for fid, face in identity.items():
        if name := (face.get("name") or "").strip():
            names.setdefault(name.casefold(), []).append(fid)

    def bind(text):
        choices = names.get(text.strip().casefold(), [])
        return choices[0] if len(choices) == 1 else None

    blocked = {fid: set() for fid in identity}
    for source, description in descriptions.items():
        for sentence in re.split(r"[.!?;]+", description or ""):
            sentence = sentence.strip()
            if any(mark in sentence for mark in '"“”'):
                continue
            if NEGATIVE.search(sentence):
                # Only an explicit negation with one grounded subject and target is
                # a veto. Uncertain, hypothetical and quoted clauses prove nothing.
                positive, count = re.subn(
                    r"\s+is not\s+|\s+isn['’]t\s+",
                    " is ",
                    sentence,
                    flags=re.IGNORECASE,
                )
                candidate = (
                    SENTENCE.fullmatch(positive)
                    if count == 1 and not NEGATIVE.search(positive)
                    else None
                )
                if candidate:
                    a = bind(candidate["subject"])
                    _, o = PREP.fullmatch(candidate["rest"].strip()).groups()
                    t = bind(o)
                    if a and t and a != t:
                        blocked[a].add((ACTIONS[candidate["verb"].lower()], t))
                continue
            match = SENTENCE.fullmatch(sentence)
            if not match:
                continue
            actor = bind(match["subject"])
            verb = ACTIONS[match["verb"].lower()]
            if actor in held or verb not in FORMS:
                continue
            rest = match["rest"].strip()
            prep, obj = PREP.fullmatch(rest).groups()
            target = bind(obj)
            # A suffix naming a place, a quotation, a namesake or a conjunction
            # never identifies an endpoint. Do not turn object holding into contact.
            person_cue = bool(
                target
                or PEOPLE.search(obj)
                or RELATIONAL.search(obj)
                or obj.casefold() in names
            )
            object_only = bool(
                OBJECT.fullmatch(obj) and not target and not PEOPLE.search(obj)
            )
            if actor and (not rest or (target and actor != target) or object_only):
                targets = (
                    []
                    if not target
                    else [
                        {
                            "preposition": (prep or "").lower(),
                            "role": prep or "target",
                            "face": target,
                        }
                    ]
                )
                entry = {"action": verb, "code": predicate(verb)[1], "targets": targets}
                if entry not in people[actor]:
                    people[actor].append(entry)
                claims[actor].append(
                    {
                        "source": source,
                        "verb": match["verb"],
                        "code": entry["code"],
                        "text": sentence,
                        "targets": targets,
                        "prefix": sentence[match.end("subject") : match.start("verb")],
                        "suffix": sentence[
                            match.end("verb") : (len(sentence) - len(obj))
                            if target
                            else len(sentence)
                        ],
                    }
                )
            elif (
                actor
                and rest
                and not person_cue
                and verb not in {"sitting", "standing", "posing"}
            ):
                if not any(x["action"] == verb for x in people[actor]):
                    gaps[actor].add("action")
            elif (
                verb in DIRECTED
                and person_cue
                and (actor or PEOPLE.search(match["subject"]))
            ):
                for fid in [actor] if actor else people:
                    if fid not in held and not any(
                        x["action"] == verb and x["targets"] for x in people[fid]
                    ):
                        gaps[fid].add(verb)
    return blocked


def plan_from_card(
    card, identity, reviewed, input_hash, geometry=None, descriptions=None, legacy=None
):
    """Describe the admitted facts and remaining actor or target slots for one still."""
    boxes = {f: v["box"] for f, v in identity.items()}
    inverse = {
        uid: f.get("immich_face_id") or f["face_id"]
        for uid, f in card["faces"].items()
        if f.get("immich_face_id") or f.get("face_namespace") == "immich"
    }
    mapping = {native: uid for uid, native in inverse.items() if native in boxes}
    valid_reviews = reviewed_observations(reviewed, mapping, identity)
    reviewed_rows = (reviewed or {}).get("claims", []) + (reviewed or {}).get(
        "individual", []
    )
    held = {
        inverse[uid]
        for uid, f in (reviewed or {}).get("faces", {}).items()
        if uid in inverse and f.get("action_withheld")
    }
    people = {f: [] for f in boxes}
    claims = {f: [] for f in boxes}
    gaps = {f: set() for f in boxes}
    for row in card.get("claims", []) + card.get("individual", []):
        subject = inverse.get(row["subject"])
        if subject not in people or subject in held:
            continue
        spans = row["spans"]
        is_review = row in reviewed_rows
        if is_review and spans not in valid_reviews.get(subject, ()):
            continue
        for i, span in enumerate(spans):
            if "verb" not in span or inverse.get(span["roles"].get("actor")) != subject:
                continue
            kind = _action(span)
            targets = _targets(spans, i, inverse)
            fact = {
                "verb": span["verb"],
                "code": span["code"],
                "targets": targets,
                "text": "".join(s.get("text", s.get("verb", "")) for s in spans),
                "source": "reviewed" if is_review else "marked_caption",
            }
            claims[subject].append(fact)
            if kind:
                actions = people[subject]
                entry = {
                    "action": kind,
                    "code": predicate(kind)[1],
                    "targets": [t for t in targets if t["preposition"] is not None],
                }
                if entry not in actions:
                    actions.append(entry)
            # Keep a known actor/action even when the caption leaves a participant unbound.
            tail = []
            for s in spans[i + 1 :]:
                if "verb" in s:
                    break
                if "text" in s:
                    tail.append(s["text"])
            if (
                row.get("unresolved_participants") or RELATIONAL.search("".join(tail))
            ) and not targets:
                gaps[subject].add(kind or "action")
    for fid, actions in (legacy or {}).items():
        if fid in held:
            continue
        for action in actions:
            if any(t["face"] in held for t in action["targets"]):
                continue
            if action not in people[fid]:
                people[fid].append(action)
            claims[fid].append(
                {
                    "verb": action["action"],
                    "code": action["code"],
                    "targets": action["targets"],
                    "source": "two_order_group_observation",
                    "text": "",
                }
            )
            if action["targets"]:
                gaps[fid].discard(action["action"])
    descriptions = descriptions or {}
    blocked = scene_evidence(descriptions, identity, people, claims, gaps, held)
    for fid, vetoes in blocked.items():
        if vetoes:
            people[fid] = [
                a
                for a in people[fid]
                if not any((a["action"], t["face"]) in vetoes for t in a["targets"])
            ]
            claims[fid] = [
                c
                for c in claims[fid]
                if not any(
                    (ACTIONS.get(c["verb"].lower()), t["face"]) in vetoes
                    for t in c["targets"]
                )
            ]

    # Source-bound, reviewed face/pose joins can fill a *posture* slot only.
    # They never manufacture a recipient or erase an unresolved relationship.
    for body in (geometry or {}).get("bodies", ()):
        face = body.get("face")
        if face not in boxes or face in held:
            continue
        p = body["points"]
        for side in ("left", "right"):
            names = [side + "_" + part for part in ("wrist", "shoulder", "hip")]
            if all(n in p for n in names):
                wrist, shoulder, hip = (p[n] for n in names)
                torso = hip[1] - shoulder[1]
                if torso > 0 and shoulder[1] - wrist[1] > 0.25 * torso:
                    entry = {
                        "action": "wrist_above_shoulder",
                        "code": "pose.wrist_above_shoulder",
                        "targets": [],
                    }
                    if entry not in people[face]:
                        people[face].append(entry)
                        claims[face].append(
                            {
                                "source": "reviewed_face_pose",
                                "verb": "has a wrist above shoulder height",
                                "code": entry["code"],
                                "text": side + " wrist above same-side shoulder",
                                "targets": [],
                            }
                        )
                    break
    missing = {}
    for face in boxes:
        if face in held:
            continue
        if not claims[face]:
            missing[face] = ["action", *sorted(gaps[face] - {"action"})]
        elif gaps[face]:
            missing[face] = sorted(gaps[face])
    plan = {
        "route_profile": ROUTE,
        "input_hash": input_hash,
        "people": people,
        "claims": claims,
        "missing": missing,
        "withheld": sorted(held),
        "blocked": {f: sorted(map(list, v)) for f, v in blocked.items() if v},
        "descriptions_hash": digest(descriptions),
    }
    plan["evidence_hash"] = digest(plan)
    return plan


_GEOMETRY_UNREAD = object()


class DependencyScan:
    """Indexed inputs for waking terminal work, using one read snapshot per reconciliation."""

    def __init__(self, root, db):
        self.root, self.db = root, db
        self.description_columns = {
            c[1] for c in db.execute("PRAGMA source.table_info(photo_descriptions)")
        }
        self.has_descriptions = bool(self.description_columns)
        config = root / "reader-geometry.json"
        self.geometry = json.loads(config.read_bytes()) if config.is_file() else {}

    def stamp(self, asset, checksum):
        if {"file_modified_at", "size_bytes"} <= self.description_columns:
            row = self.db.execute(
                "SELECT file_modified_at,size_bytes FROM source.photo_descriptions WHERE asset=? AND checksum=?",
                (asset, checksum),
            ).fetchone()
            if row and any(value is not None for value in row):
                return list(row)
        return None

    def marker(self, asset, *, geometry=_GEOMETRY_UNREAD):
        row = self.db.execute(
            "SELECT p.checksum,p.path,r.card FROM photos p LEFT JOIN reviewed r ON r.photo=p.id WHERE p.id=?",
            (asset,),
        ).fetchone()
        if row is None:
            return None
        native = list(
            self.db.execute(
                "SELECT face,box,name,person FROM source.faces WHERE photo=? ORDER BY face",
                (asset,),
            )
        )
        captions = list(
            self.db.execute(
                """SELECT asset,input,status,json_extract(outcome,'$.action'),
            json_extract(outcome,'$.verb'),json_extract(outcome,'$.code'),json_extract(outcome,'$.parts'),
            json_extract(outcome,'$.reviewed_action') FROM jobs WHERE photo=? ORDER BY asset""",
                (asset,),
            )
        )
        text = (
            self.db.execute(
                "SELECT checksum,native_description,saved_summary FROM source.photo_descriptions WHERE asset=?",
                (asset,),
            ).fetchone()
            if self.has_descriptions
            else None
        )
        # The publisher installs member receipts by atomic rename in this directory.
        try:
            participant_revision = (
                (self.root / "reader-participants" / asset).stat().st_mtime_ns
            )
        except FileNotFoundError:
            participant_revision = None
        # Keep legacy markers stable. Only reviewed poses affect named actions.
        # Frozen receipts must wake if the active registry changed or disappeared.
        compat = self.geometry.get("compatibility")
        geometry_policy = []
        if compat and self.geometry.get("reviews", {}).get(asset):
            from reader_geometry import load, registry_bytes
            if geometry is _GEOMETRY_UNREAD:
                scope = self.db.execute("SELECT owner,library FROM scope").fetchone()
                boxes = {face: json.loads(box) for face, box, _, _ in native}
                selected = load(self.geometry, self.root, scope, asset, row[0], row[1], boxes)
                geometry = selected[0] if selected else {}
            try:
                actual = hashlib.sha256(registry_bytes(self.geometry)).hexdigest()
            except (OSError, ValueError):
                actual = None
            # Keep pre-upgrade markers for still-valid, exact Mac reviews.
            if geometry.get("selected_profile") != self.geometry["profile"] or not any(
                body.get("face") for body in geometry.get("bodies", ())
            ):
                geometry_policy = [compat["bundle_sha256"], compat["registry_sha256"], actual]
        return digest(
            [
                ROUTE,
                row,
                native,
                captions,
                text,
                self.stamp(asset, row[0]),
                participant_revision,
                self.geometry.get("profile"),
                self.geometry.get("reviews", {}).get(asset),
                *geometry_policy,
            ]
        )


def plan_for_asset(root: Path, asset: str, *, db=None):
    """Read the current private scope. An optional caller-owned snapshot amortizes batch reads."""
    if db is None:
        with closing(
            sqlite3.connect((root / "library.sqlite3").as_uri() + "?mode=ro", uri=True)
        ) as conn:
            conn.execute(
                "ATTACH DATABASE ? AS source",
                ((root / "reader-identity.sqlite3").as_uri() + "?mode=ro",),
            )
            conn.execute("BEGIN")
            return plan_for_asset(root, asset, db=conn)
    from group_activity_worker import eligible
    from library_review import photo_card
    from reader_geometry import load as load_geometry

    owner, library, stamp = db.execute(
        "SELECT owner,library,observed FROM source.metadata"
    ).fetchone()
    if (
        db.execute("SELECT owner,library FROM scope").fetchone() != (owner, library)
        or not 0 <= time.time() - stamp < 900
    ):
        raise ValueError("Identity inventory requires refresh")
    result = db.execute(
        """SELECT p.id,p.path,p.day,p.tags,r.card,p.checksum FROM photos p
        JOIN source.photos s ON s.asset=p.id AND s.checksum=p.checksum AND s.path=p.path
        LEFT JOIN reviewed r ON r.photo=p.id WHERE p.id=?""",
        (asset,),
    ).fetchone()
    if result is None:
        return None
    row, checksum = result[:5], result[5]
    reviewed = json.loads(row[4] or "{}")
    if not eligible(reviewed):
        return None
    identity = {
        f: {"box": json.loads(b), "name": n, "person": pid}
        for f, b, n, pid in db.execute(
            "SELECT face,box,name,person FROM source.faces WHERE photo=? ORDER BY face",
            (asset,),
        )
    }
    if not identity:
        return None
    boxes = {f: n["box"] for f, n in identity.items()}
    decisions = {}
    folder = root / "reader-participants" / asset
    for f in identity:
        path = folder / (f + ".json")
        if path.is_file() and path.stat().st_size < 65536:
            decisions[f] = json.loads(path.read_bytes())
    card = photo_card(db, row, identity, decisions, checksum)
    geometry = {}
    config = root / "reader-geometry.json"
    if config.is_file():
        cfg = json.loads(config.read_bytes())
        # No named posture can be reused without a geometry-versioned review.
        if cfg.get("reviews", {}).get(asset):
            stored = load_geometry(cfg, root, (owner, library), asset, checksum, row[1], boxes)
            if stored:
                geometry, _ = stored
    descriptions = {}
    if db.execute(
        "SELECT 1 FROM source.sqlite_master WHERE name='photo_descriptions'"
    ).fetchone():
        texts = db.execute(
            "SELECT native_description,saved_summary FROM source.photo_descriptions WHERE asset=? AND checksum=?",
            (asset, checksum),
        ).fetchone()
        if texts:
            descriptions = {
                k: v
                for k, v in zip(("native_description", "saved_summary"), texts)
                if v
            }
    scan = DependencyScan(root, db)
    stamp = scan.stamp(asset, checksum)
    key = source_key(asset, checksum, boxes)
    path = root / "reader-group-activity" / (asset + ".json")
    legacy = None
    if path.is_file():
        historical = json.loads(path.read_bytes())
        if (
            historical.get("source_stamp") is not None
            and stamp != historical["source_stamp"]
        ):
            historical = {}
        if "route_profile" in historical:
            historical = historical.get("legacy_raw") or {}
        from group_activity import PROFILE

        if (
            historical.get("profile") == PROFILE
            and historical.get("input_hash") == key
            and set(historical.get("people", {})) == set(boxes)
        ):
            legacy = historical["people"]
    plan = plan_from_card(card, identity, reviewed, key, geometry, descriptions, legacy)
    plan["source_stamp"] = stamp
    plan["evidence_hash"] = digest([plan["evidence_hash"], stamp])
    plan["dependency_marker"] = scan.marker(asset, geometry=geometry)
    return plan
