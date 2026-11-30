"""Project saved observations into native-face-bound, name-independent spans."""

import hashlib
import json
import re

from caption_participants import PEOPLE, candidate_phrases
from face_layout import single_row
from journey_faces import VERBS as INDIVIDUAL_VERBS
from openlabel_album import stable_id

VERBS = {**INDIVIDUAL_VERBS, "wears": "ACT.006", "waves": "ACT.004", "poses": "ACT.019"}

GERUNDS = dict(
    zip(
        (
            "standing",
            "sitting",
            "smiling",
            "resting",
            "looking",
            "facing",
            "holding",
            "hugging",
            "walking",
            "crouching",
            "kneeling",
            "leaning",
            "kissing",
        ),
        (
            "stands",
            "sits",
            "smiles",
            "rests",
            "looks",
            "faces",
            "holds",
            "hugs",
            "walks",
            "crouches",
            "kneels",
            "leans",
            "kisses",
        ),
    )
)
GERUNDS.update(wearing="wears", waving="waves", posing="poses")
SECONDARY = re.compile(
    r"(?:(?:\band\b|\bwhile\b|,)\s+(?:is\s+)?(?P<finite>"
    + "|".join(sorted(VERBS, key=len, reverse=True))
    + r")\b|\b(?P<gerund>"
    + "|".join(GERUNDS)
    + r")\b)"
)


def action_spans(photo: str, face: str, value: dict) -> list[dict]:
    """Tag saved subject predicates; stop extending scope after another person/clause.

    This is literal span projection, not inference of an action or its participants.
    The primary verb/code is preserved. Conjoined verbs are linked only before a
    possible competing person or relative clause; ambiguous tails stay literal.
    """
    text, verb = value.get("action"), value.get("verb")
    if not isinstance(text, str) or not verb or not text.startswith(verb):
        return []
    if len(text) > len(verb) and text[len(verb)].isalpha():
        return []
    selected = [(0, len(verb), value.get("code") or VERBS.get(GERUNDS.get(verb, verb)))]
    stop = re.search(r"\b(?:who|whose|which|that)\b", text)
    people = PEOPLE.search(text)
    boundary = (
        min(m.start() for m in (stop, people) if m) if stop or people else len(text)
    )
    for match in SECONDARY.finditer(text, len(verb)):
        group = "finite" if match["finite"] else "gerund"
        start, end = match.span(group)
        if start >= boundary:
            break
        word = text[start:end]
        if word in {
            "smiling",
            "resting",
            "standing",
            "sitting",
            "crouching",
            "kneeling",
            "leaning",
            "posing",
        }:
            tail = text[end:].lstrip()
            if PEOPLE.match(tail) or re.match(
                r"(?:dog|cat|puppy|kitten|pet|statue|painting|photograph)\b", tail
            ):
                # "a smiling child" describes the child, not the marked subject.
                continue
        selected.append((start, end, VERBS.get(GERUNDS.get(word, word))))
    spans, offset = [], 0
    for start, end, code in selected:
        if not code:
            continue
        if start > offset:
            spans.append({"text": text[offset:start]})
        spans.append(
            {
                "verb": text[start:end],
                "id": stable_id(photo, face, "saved action", str(start)),
                "code": code,
                "roles": {"actor": face},
            }
        )
        offset = end
    if offset < len(text):
        spans.append({"text": text[offset:]})
    return spans


def unresolved_mentions(value: dict) -> list[str]:
    """Expose missing participant grounding separately from the known action actor."""
    # Reused captions already replaced their generic subject with a saved native
    # placeholder. Do not misreport that known subject as an unlinked companion.
    text = (
        "".join(p for p in value["parts"] if isinstance(p, str))
        if value.get("parts") and not value.get("verb")
        else value.get("action") or ""
    )
    return candidate_phrases([text])


def parts_spans(photo: str, parts: list, mapping: dict) -> list[dict]:
    """Preserve every saved native placeholder, never substitute all with the actor."""
    spans, actor = [], None
    for part in parts:
        if isinstance(part, dict):
            actor = (
                mapping.get(part.get("face_id"))
                if part.get("namespace") == "immich"
                else None
            )
            spans.append(
                {"face": actor}
                if actor
                else {"text": part.get("fallback", "Unlinked person")}
            )
            continue
        if not isinstance(part, str) or not part:
            continue
        forms = "|".join(sorted([*VERBS, *GERUNDS], key=len, reverse=True))
        reading = re.match(r"\s*(?P<verb>" + forms + r")\b", part)
        if reading is None:
            reading = re.search(r"\b(?:is|are)\s+(?P<verb>" + forms + r")\b", part)
            if reading and (
                PEOPLE.search(part[: reading.start()])
                or re.search(r"\b(?:who|which|that)\b", part[: reading.start()])
            ):
                reading = None
        if actor and reading:
            start = reading.start("verb")
            stripped, verb = part[start:], reading["verb"]
            if start:
                spans.append({"text": part[:start]})
            spans.extend(action_spans(photo, actor, {"action": stripped, "verb": verb}))
        else:
            spans.append({"text": part})
    return spans


def participant_key(
    photo: str, face: str, action: str, checksum: str, identity: dict
) -> str:
    """Bind a mention decision to exact caption, original and native face geometry."""
    payload = [
        photo,
        face,
        action,
        checksum,
        sorted((fid, row["box"]) for fid, row in identity.items()),
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def link_participants(
    spans: list[dict], decision: dict, mapping: dict, *, boxes=None
) -> tuple[list[dict], list[str]]:
    """Replace only validated literal mentions; preserve action controls and unknowns."""
    unresolved = []
    for mention in decision.get("mentions", []):
        words = mention["words"]
        refs = [
            mapping.get(ref["face_id"])
            for ref in mention.get("faces", [])
            if ref.get("namespace") == "immich"
        ]
        positions = [i for i, span in enumerate(spans) if words in span.get("text", "")]
        if (
            mention.get("reason")
            or not refs
            or None in refs
            or len(positions) != 1
            or spans[positions[0]]["text"].count(words) != 1
        ):
            unresolved.append(words)
            continue
        i = positions[0]
        before, after = spans[i]["text"].split(words, 1)
        preceding = next((span for span in reversed(spans[:i]) if "verb" in span), None)
        # A plural mention identifies people in the scene, not the subject's
        # immediate neighbours. Only refine simple posture captions in a clear row.
        if (
            boxes is not None
            and preceding
            and preceding["verb"] in {"stands", "sits", "poses"}
            and len(refs) > 1
            and before.strip() in {"next to", "beside"}
        ):
            order = single_row(boxes)
            actor = preceding["roles"].get("actor")
            adjacent = [
                fid
                for fid in refs
                if actor in order
                and fid in order
                and abs(order.index(fid) - order.index(actor)) == 1
            ]
            if adjacent:
                refs = adjacent
            else:
                before = " with "
        replacement = [{"text": before}]
        for number, face in enumerate(refs):
            if number:
                replacement.append({"text": " and "})
            replacement.append({"face": face})
        replacement.append({"text": after})
        # A mention belongs to its preceding predicate, not every action in the
        # sentence (standing beside someone does not make them hold the object).
        if preceding is not None:
            preceding.setdefault("participants", []).extend(
                {"face": face, "role": "referenced person"} for face in refs
            )
        spans = [*spans[:i], *replacement, *spans[i + 1 :]]
    return spans, unresolved


def link_extra_actions(
    photo: str, face: str, spans: list[dict], verified: list[dict]
) -> list[dict]:
    """Promote only exact, separately actor-verified secondary literal spans."""
    for entry in verified:
        word = entry["words"]
        code = VERBS.get(GERUNDS.get(word, word))
        positions = [i for i, span in enumerate(spans) if word in span.get("text", "")]
        if (
            not code
            or len(positions) != 1
            or spans[positions[0]]["text"].count(word) != 1
        ):
            continue
        i = positions[0]
        before, after = spans[i]["text"].split(word)
        spans = [
            *spans[:i],
            {"text": before},
            {
                "verb": word,
                "code": code,
                "id": stable_id(photo, face, "verified secondary", str(entry["start"])),
                "roles": {"actor": face},
            },
            {"text": after},
            *spans[i + 1 :],
        ]
    return spans


def validate_card(card: dict) -> dict:
    """Reject dangling source/actor links before delivery; return aggregate coverage."""
    faces = card["faces"]
    actions, ids = 0, set()
    for face in faces.values():
        if not face.get("face_id"):
            raise ValueError("Face has no source ID")
    for claim in card["claims"] + card["individual"]:
        if claim["subject"] not in faces:
            raise ValueError("Missing subject face")
        for span in claim["spans"]:
            if "face" in span and span["face"] not in faces:
                raise ValueError("Dangling person link")
            if "verb" in span:
                if not span.get("id") or not span.get("code") or not span.get("roles"):
                    raise ValueError("Missing action identity/roles")
                if any(fid not in faces for fid in span["roles"].values()):
                    raise ValueError("Dangling action participant")
                if any(
                    ref.get("face") not in faces for ref in span.get("participants", [])
                ):
                    raise ValueError("Dangling referenced participant")
                if span["id"] in ids:
                    raise ValueError("Duplicate action occurrence")
                ids.add(span["id"])
                actions += 1
    if any(
        fid not in faces
        for mention in card.get("mentions", [])
        for fid in mention["faces"]
    ):
        raise ValueError("Dangling caption mention")
    return {"faces": len(faces), "actions": actions}
