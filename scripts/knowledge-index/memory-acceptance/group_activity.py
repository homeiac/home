"""Infer person actions together in the full scene and retain native occurrence IDs."""

import hashlib
import json
import re
from collections import defaultdict
from io import BytesIO

from journey_faces import VERBS
from PIL import ImageDraw

# Each predicate has a stable code, singular form and plural form.
FORMS = {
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
an empty preposition and its target label. Examples of verbs: """ + ", ".join(FORMS)


def source_key(asset, checksum, boxes):
    return hashlib.sha256(
        json.dumps(
            [PROFILE, asset, checksum, sorted(boxes.items())], sort_keys=True
        ).encode()
    ).hexdigest()


def observe_scene(image, boxes, call):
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
        for start in range(0, len(ids), 4):
            wanted = list(labels)[start : start + 4]
            output = call(
                encoded.getvalue(), PROMPT + "\nRequested labels: " + json.dumps(wanted)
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
                    facts.add((action, prep, labels.get(target)))
                answers[labels[label]] = facts
            if seen != set(wanted):
                raise ValueError("Missing person in scene response")
        passes.append(answers)
    people = {}
    for fid in ordered:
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


def group_clauses(people):
    """Retain the actor set, predicate and directed recipients of each group claim."""
    grouped = defaultdict(list)
    for actor, actions in people.items():
        for entry in actions:
            targets = tuple((t["preposition"], t["face"]) for t in entry["targets"])
            grouped[entry["action"], targets].append(actor)
    clauses = []
    for (action, targets), actors in sorted(grouped.items()):
        spans = []
        for i, fid in enumerate(actors):
            if i:
                sep = (
                    " and "
                    if len(actors) == 2
                    else ", and "
                    if i == len(actors) - 1
                    else ", "
                )
                spans.append({"text": sep})
            spans.append({"face": fid})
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
        for prep, target in targets:
            spans.extend([{"text": f" {prep} " if prep else " "}, {"face": target}])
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


def project(card, decision, checksum, identity):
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
    names = {fid: card["faces"][mapping[fid]]["name"] for fid in people}
    claims = []
    for actor, actions in people.items():
        uid = mapping[actor]
        spans = [{"face": uid}]
        if not actions:
            spans.append({"text": " · action unclear"})
        for i, action in enumerate(actions):
            kind = action["action"]
            spans.append({"text": " and " if i else " "})
            spans.append(
                {
                    "verb": predicate(kind)[0],
                    "code": action["code"],
                    "id": stable_id(card["asset"], PROFILE, actor, kind),
                    "roles": {"actor": uid},
                    "participants": [
                        {
                            "role": t["preposition"] or "target",
                            "face": mapping[t["face"]],
                        }
                        for t in action["targets"]
                    ],
                }
            )
            for target in action["targets"]:
                spans.extend(
                    [
                        {
                            "text": (" " + target["preposition"] + " ")
                            if target["preposition"]
                            else " "
                        },
                        {"face": mapping[target["face"]]},
                    ]
                )
        claims.append({"subject": uid, "spans": spans})
    sentences = []
    for group in group_clauses(people):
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
        sentences.append({"spans": spans})
    card["group_activity"] = {
        "sentences": sentences,
        "summary": summarize(people, names),
        "observations": claims,
    }
