"""Infer person actions together in the full scene and retain native occurrence IDs."""

import hashlib
import json
import re
from collections import defaultdict
from io import BytesIO

from PIL import ImageDraw

from face_layout import single_row
from journey_faces import VERBS

# Each predicate has a stable code, singular form and plural form.
FORMS = {
    "posing": ("poses", "pose"),
    "wearing": ("wears", "wear"),
    "waving": ("waves", "wave"),
    "wrist_above_shoulder": (
        "has a wrist above shoulder height",
        "have a wrist above shoulder height",
    ),
    "standing": ("stands", "stand"),
    "sitting": ("sits", "sit"),
    "smiling": ("smiles", "smile"),
    "looking": ("looks", "look"),
    "holding": ("holds", "hold"),
    "hugging": ("hugs", "hug"),
    "walking": ("walks", "walk"),
    "kneeling": ("kneels", "kneel"),
    "leaning": ("leans", "lean"),
    "resting": ("rests", "rest"),
    "crouching": ("crouches", "crouch"),
    "facing": ("faces", "face"),
    "kissing": ("kisses", "kiss"),
    "clapping": ("claps", "clap"),
    "singing": ("sings", "sing"),
    "dancing": ("dances", "dance"),
    "playing": ("plays", "play"),
    "speaking": ("speaks", "speak"),
    "watching": ("watches", "watch"),
    "listening": ("listens", "listen"),
}
CODES = {
    **VERBS,
    "poses": "ACT.019",
    "wears": "ACT.006",
    "waves": "ACT.004",
    "has a wrist above shoulder height": "pose.wrist_above_shoulder",
    "claps": "ACT.027",
    "sings": "ACT.028",
    "dances": "ACT.029",
    "plays": "ACT.030",
    "watches": "ACT.031",
    "listens": "ACT.032",
    "speaks": "ACT.024",
}
PREPOSITIONS = ("for", "at", "to", "with", "toward")
PROFILE = "group-visible-actions-v2"


def predicate(action, plural=False):
    """Keep a visible verb outside the starting vocabulary under its own stable key."""
    if action in FORMS:
        return FORMS[action][int(plural)], CODES[FORMS[action][0]]
    if not isinstance(action, str) or not re.fullmatch(r"[a-z]{1,28}ing", action):
        raise ValueError("Expected one English action verb ending in -ing")
    return ("are " if plural else "is ") + action, "activity.en." + action


PROMPT = """Read this full photograph. Each numbered rectangle marks a face.
For EACH requested label report the actions that person's body visibly supports.
Prefer specific activities over generic posture. A person can perform several actions.
For a directed interaction, include the other person's box and the preposition ONLY
when the scene supports that particular relationship. Co-presence alone is insufficient.
Do not infer intent, audio, identity, or cross between panels or a depicted scene
and the physical scene. Use empty actions if unclear. Include every requested label
exactly once. Return JSON rows as {"people":[{"label":1,"actions":[
{"action":"clapping","preposition":"","target":0}]}]}. Use 0 and empty preposition
for no verified target. Use one lowercase English -ing verb per action. Reuse a listed verb when it fits;
otherwise supply the specific visible verb, such as rowing. A direct object takes
an empty preposition and its target label. Examples of verbs: """ + ", ".join(
    a for a in FORMS if a.endswith("ing")
)


def source_key(asset, checksum, boxes):
    return hashlib.sha256(
        json.dumps(
            [PROFILE, asset, checksum, sorted(boxes.items())], sort_keys=True
        ).encode()
    ).hexdigest()


def observe_scene(image, boxes, call, missing=None):
    """Two independent label orders; retain agreed actions even if target disagrees."""
    ordered = sorted(boxes)
    passes = []
    for pass_index, ids in enumerate((ordered, ordered[::-1])):
        labels = dict(enumerate(ids, 1 + pass_index * len(ids)))
        marked = image.copy()
        draw = ImageDraw.Draw(marked)
        for label, fid in labels.items():
            x, y, r, b = [round(v * n) for v, n in zip(boxes[fid], marked.size * 2)]
            draw.rectangle((x, y, r, b), outline="yellow", width=2)
            draw.text(
                (x, y), str(label), fill="white", stroke_fill="black", stroke_width=2
            )
        encoded = BytesIO()
        marked.save(encoded, "JPEG", quality=90)
        answers = {}
        # Bound response size while keeping every face visible in all calls.
        requested = [
            label for label, fid in labels.items() if missing is None or fid in missing
        ]
        for start in range(0, len(requested), 4):
            wanted = requested[start : start + 4]
            hints = {
                n: missing[labels[n]]
                for n in wanted
                if missing and missing[labels[n]] != ["action"]
            }
            instruction = (
                (
                    "\nResolve the specified visible person targets. The slot 'action' also requests visible actor actions: "
                    + json.dumps(hints)
                )
                if hints
                else ""
            )
            output = call(
                encoded.getvalue(),
                PROMPT + instruction + "\nRequested labels: " + json.dumps(wanted),
            )
            seen = set()
            for row in output["people"]:
                label = row["label"]
                if type(label) is not int or label not in wanted or label in seen:
                    raise ValueError("Invalid or duplicate subject")
                seen.add(label)
                facts = set()
                for item in row["actions"]:
                    action, prep, target = (
                        item["action"],
                        item["preposition"],
                        item["target"],
                    )
                    if action == "wrist_above_shoulder":
                        raise ValueError(
                            "Posture measurement is reserved for saved joints"
                        )
                    predicate(action)
                    if type(target) is not int:
                        raise ValueError("Invalid action")
                    if (target == 0 and prep != "") or (
                        target != 0
                        and (
                            target == label
                            or target not in labels
                            or prep not in (*PREPOSITIONS, "")
                        )
                    ):
                        raise ValueError("Invalid action target")
                    if (
                        missing is None
                        or "action" in missing[labels[label]]
                        or (action in missing[labels[label]] and target)
                    ):
                        facts.add((action, prep, labels.get(target)))
                answers[labels[label]] = facts
            if seen != set(wanted):
                raise ValueError("Missing person in scene response")
        passes.append(answers)
    people = {}
    for fid in ordered:
        if missing is not None and fid not in missing:
            continue
        first, second = (p[fid] for p in passes)
        actions = []
        for action in sorted({a for a, _, _ in first} & {a for a, _, _ in second}):
            targets = sorted((p, t) for a, p, t in first & second if a == action and t)
            actions.append(
                {
                    "action": action,
                    "code": predicate(action)[1],
                    "targets": [{"preposition": p, "face": t} for p, t in targets],
                }
            )
        people[fid] = actions
    return people


def face_list(ids):
    spans = []
    for i, fid in enumerate(ids):
        if i:
            separator = ", " if i < len(ids) - 1 else " and " if i == 1 else ", and "
            spans.append({"text": separator})
        spans.append({"face": fid})
    return spans


def target_spans(targets):
    by_preposition = defaultdict(list)
    for prep, fid in targets:
        by_preposition[prep].append(fid)
    spans = []
    for prep, ids in by_preposition.items():
        spans.append({"text": f" {prep} " if prep else " "})
        spans.extend(face_list(ids))
    return spans


def group_clauses(people, order=()):
    """Retain the actor set, predicate and directed recipients of each group claim."""
    grouped = defaultdict(list)
    for actor, actions in people.items():
        for entry in actions:
            targets = tuple((t["preposition"], t["face"]) for t in entry["targets"])
            grouped[entry["action"], targets].append(actor)
    clauses = []
    for (action, targets), actors in sorted(grouped.items()):
        if (
            order
            and set(actors) == set(order)
            and not targets
            and action in {"standing", "sitting"}
        ):
            if len(order) == 3:
                left, middle, right = order
                verb, code = predicate(action)
                clauses.append(
                    [
                        {"face": middle},
                        {"text": " "},
                        {
                            "verb": verb + " between",
                            "code": code,
                            "actors": [middle],
                            "targets": [("photo left", left), ("photo right", right)],
                        },
                        {"text": " "},
                        {"face": left},
                        {"text": " and "},
                        {"face": right},
                        {"text": "."},
                    ]
                )
                continue
            actors = list(order)
            spans = [{"text": "From left to right in the photo, "}, *face_list(actors)]
        else:
            spans = face_list(actors)
        spans.extend(
            [
                {"text": " "},
                {
                    "verb": predicate(action, len(actors) > 1)[0],
                    "code": predicate(action)[1],
                    "actors": actors,
                    "targets": targets,
                },
            ]
        )
        spans.extend(target_spans(targets))
        spans.append({"text": "."})
        clauses.append(spans)
    return clauses


def summarize(people, names):
    return " ".join(
        "".join(
            names[s["face"]] if "face" in s else s.get("text", s.get("verb"))
            for s in spans
        )
        for spans in group_clauses(people)
    )


def reviewed_observations(reviewed, mapping, identity):
    """Reuse saved action spans only when every referenced native occurrence still matches."""
    if not reviewed or reviewed.get("media_type", "Photo") != "Photo":
        return {}
    valid = {}
    for uid, face in reviewed["faces"].items():
        native = face.get("immich_face_id") or (
            face["face_id"] if face["face_namespace"] == "immich" else None
        )
        if native not in mapping or mapping[native] != uid or face.get("depicted_in"):
            continue
        x, y, r, b = [max(0, min(1, n)) for n in identity[native]["box"]]
        w, h = reviewed["width"], reviewed["height"]
        expected = ((x + r) * w / 2, (y + b) * h / 2, (r - x) * w, (b - y) * h)
        if all(abs(a - b) <= 1.0 for a, b in zip(face["box"], expected, strict=True)):
            valid[uid] = native
    result = defaultdict(list)
    for claim in reviewed.get("claims", []) + reviewed.get("individual", []):
        spans = claim["spans"]
        subjects = {s["face"] for s in spans if "face" in s} | {claim["subject"]}
        verbs = [s for s in spans if "verb" in s]
        if not verbs:
            continue
        for verb in verbs:
            subjects.update(verb["roles"].values())
            subjects.update(p["face"] for p in verb.get("participants", []))
        if subjects <= valid.keys():
            sentences = result[valid[claim["subject"]]]
            if spans not in sentences:
                sentences.append(spans)
    return result


def _covers(span, action, targets):
    existing = {(k, v) for k, v in span["roles"].items() if k != "actor"}
    existing.update((q["role"], q["face"]) for q in span.get("participants", ()))
    # Two-order outputs provide surface prepositions. A direct object
    # matching an existing typed held person/recipient adds no new fact.
    normalized = {
        (
            "target"
            if k in {"held_person", "recipient", "participant"}
            and action["action"] in {"holding", "hugging", "kissing"}
            else k,
            v,
        )
        for k, v in existing
    }
    return not targets or targets <= existing or targets <= normalized


def project(card, decision, checksum, identity, reviewed=None):
    """Project a saved decision only for the same original and face geometry."""
    from openlabel_album import stable_id

    boxes = {fid: v["box"] for fid, v in identity.items()}
    if decision.get("profile") != PROFILE or decision.get("input_hash") != source_key(
        card["asset"], checksum, boxes
    ):
        return
    people = decision["people"]
    if set(people) != set(boxes):
        return
    mapping = {
        v.get("immich_face_id") or v["face_id"]: k
        for k, v in card["faces"].items()
        if v.get("immich_face_id") or v.get("face_namespace") == "immich"
    }
    # A new native detection can predate its legacy per-face queue row.
    for fid in people.keys() - mapping.keys():
        value = identity[fid]
        x, y, r, b = [max(0, min(1, n)) for n in value["box"]]
        uid = stable_id(card["asset"], "immich", fid)
        card["faces"][uid] = {
            "face_namespace": "immich",
            "face_id": fid,
            "name": value.get("name") or "Unnamed person",
            "unnamed": not value.get("name"),
            "person_id": value.get("person"),
            "box": [
                (x + r) * card["width"] / 2,
                (y + b) * card["height"] / 2,
                (r - x) * card["width"],
                (b - y) * card["height"],
            ],
        }
        mapping[fid] = uid
    saved = reviewed_observations(reviewed, mapping, identity)
    if decision.get("route_profile"):
        # The reader has freshly prepared these rows, including bound participant decisions.
        # Keep their original wording, source object and exact roles.
        saved = reviewed_observations(card, mapping, identity)
    for fid, facts in decision.get("saved_claims", {}).items():
        for fact in facts:
            if (
                fact["source"] not in {"native_description", "saved_summary"}
                or fid not in mapping
            ):
                continue
            targets = fact["targets"]
            if any(t["face"] not in mapping for t in targets):
                continue
            uid = mapping[fid]
            desired = {mapping[t["face"]] for t in targets}
            existing = [
                s
                for sentence in saved.get(fid, [])
                for s in sentence
                if "verb" in s
                and s["code"] == fact["code"]
                and s["roles"].get("actor") == uid
            ]
            if any(
                desired
                == (
                    {v for k, v in s["roles"].items() if k != "actor"}
                    | {p["face"] for p in s.get("participants", [])}
                )
                for s in existing
            ):
                continue
            spans = [
                {"face": uid},
                {"text": fact["prefix"]},
                {
                    "verb": fact["verb"],
                    "code": fact["code"],
                    "id": stable_id(card["asset"], PROFILE, fid, fact["text"]),
                    "roles": {"actor": uid},
                    "participants": [
                        {"role": t["role"], "face": mapping[t["face"]]} for t in targets
                    ],
                },
                {"text": fact["suffix"]},
            ]
            spans.extend({"face": mapping[t["face"]]} for t in targets)
            spans.append({"text": "."})
            saved.setdefault(fid, []).append(spans)
    supplemental = {}
    for fid, actions in people.items():
        known = [
            span
            for sentence in saved.get(fid, ())
            for span in sentence
            if "verb" in span
        ]
        supplemental[fid] = []
        for action in actions:
            uid = mapping[fid]
            # Code alone conflates, for example, "looks" and "faces" or
            # "holds a cup" and "holds a child". Compare predicate and native role endpoints.
            forms = {action["action"], predicate(action["action"])[0]}
            matches = [
                s
                for s in known
                if s["code"] == action["code"]
                and s["roles"].get("actor") == uid
                and s["verb"].lower() in forms
            ]
            targets = {
                (t.get("role") or t["preposition"] or "target", mapping[t["face"]])
                for t in action["targets"]
            }

            if not any(_covers(span, action, targets) for span in matches):
                supplemental[fid].append(action)
    claims = []
    originals = card.get("claims", []) + card.get("individual", [])
    reused_rows = []
    for actor, actions in supplemental.items():
        uid = mapping[actor]
        spans = []
        for sentence in saved.get(actor, []):
            if spans:
                spans.append({"text": " "})
            spans.extend(sentence)
        if spans and actions:
            spans.append({"text": " "})
        if not spans or actions:
            spans.append({"face": uid})
        if not actions and actor not in saved:
            spans.append({"text": " · action unclear"})
        for i, action in enumerate(actions):
            kind = action["action"]
            spans.append({"text": " and " if i else " "})
            spans.append(
                {
                    "verb": predicate(kind)[0],
                    "code": action["code"],
                    "id": stable_id(
                        card["asset"],
                        PROFILE,
                        actor,
                        kind,
                        json.dumps(action["targets"], sort_keys=True),
                    ),
                    "roles": {"actor": uid},
                    "participants": [
                        {
                            "role": t.get("role") or t["preposition"] or "target",
                            "face": mapping[t["face"]],
                        }
                        for t in action["targets"]
                    ],
                }
            )
            spans.extend(
                target_spans(
                    (t["preposition"], mapping[t["face"]]) for t in action["targets"]
                )
            )
        observation = {"subject": uid, "spans": spans}
        for index, original in enumerate(originals):
            if original["subject"] == uid and original["spans"] in saved.get(actor, []):
                reused_rows.append(index)
                observation["includes_review"] = True
                if original.get("unresolved_participants"):
                    missing = observation.setdefault("unresolved_participants", [])
                    missing.extend(
                        ref
                        for ref in original["unresolved_participants"]
                        if ref not in missing
                    )
        claims.append(observation)
    sentences = []
    for group in group_clauses(supplemental, single_row(boxes)):
        spans = []
        for span in group:
            if "face" in span:
                spans.append({"face": mapping[span["face"]]})
            elif "verb" in span:
                actors, targets = span["actors"], span["targets"]
                spans.append(
                    {
                        "verb": span["verb"],
                        "code": span["code"],
                        "id": stable_id(
                            card["asset"],
                            PROFILE,
                            json.dumps([actors, span["verb"], targets]),
                        ),
                        "roles": {
                            "actor" if i == 0 else f"actor-{i}": mapping[fid]
                            for i, fid in enumerate(actors)
                        },
                        "participants": [
                            {"role": prep or "target", "face": mapping[t]}
                            for prep, t in targets
                        ],
                    }
                )
            else:
                spans.append(span)
        sentences.append(
            {
                "spans": spans,
                "group_context": len(actors) > 1
                or any(p == "photo left" for p, _ in targets),
            }
        )
    for actor in sorted(saved):
        for sentence in saved[actor]:
            sentences.append({"spans": sentence, "source": "reviewed"})
    summary = " ".join(
        "".join(
            card["faces"][s["face"]]["name"]
            if "face" in s
            else s.get("text", s.get("verb"))
            for s in clause["spans"]
        )
        for clause in sentences
    )
    card["group_activity"] = {
        "sentences": sentences,
        "summary": summary,
        "observations": claims,
        "reused_rows": reused_rows,
    }
