"""Join verified stored poses to private photo detail without running extraction."""
import base64
import hashlib
import importlib.util
import json
import logging
import sqlite3
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=2)
def open_store(adapter: str, expected: str, directory: str):
    """Use the configured producer's pinned verification and deletion fences."""
    if hashlib.sha256(Path(adapter).read_bytes()).hexdigest() != expected:
        raise ValueError("geometry adapter version changed")
    spec = importlib.util.spec_from_file_location("reader_pose_store", adapter)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not (Path(directory) / "manifest.sqlite3").is_file():
        raise ValueError("geometry store unavailable")
    return module.Store(directory), module.digest


def checked_links(review, evidence, boxes, digest):
    """Accept reviewed one-to-one links only for the exact geometry and face inventory."""
    if (review.get("payload_sha256") != digest(evidence)
            or review.get("face_boxes_sha256") != digest(boxes)):
        return {}
    pairs = review["links"]
    valid_bodies = {b["observation_index"] for b in evidence["bodies"] if b.get("joints")}
    if (any(body not in valid_bodies or face not in boxes for body, face in pairs)
            or len({body for body, _ in pairs}) != len(pairs)
            or len({face for _, face in pairs}) != len(pairs)):
        return {}
    return dict(pairs)


def attach(card, root, scope, checksum, identity):
    """Load one detail card. Missing or outdated evidence leaves saved actions usable."""
    config = root / "reader-geometry.json"
    if not config.is_file():
        return
    try:
        cfg = json.loads(config.read_bytes())
        store, digest = open_store(cfg["adapter"], cfg["adapter_sha256"], cfg["store"])
        evidence = store.get(digest(list(scope)), card["asset"], checksum, cfg["profile"])
        if evidence is None:
            return
        review = cfg.get("reviews", {}).get(card["asset"], {})
        boxes = {fid: f["box"] for fid, f in identity.items()}
        links = checked_links(review, evidence, boxes, digest)
        bodies = []
        for body in evidence["bodies"]:
            points = {j["name"]: [j["x"], j["y"]] for j in body.get("joints") or [] if j["usable"]}
            if points:
                index = body["observation_index"]
                bodies.append({"index": index, "face": links.get(index), "points": points})
        geometry = {"bodies": bodies, "size": evidence["transform"]["inference_wh"]}
        if bodies:
            raw = store.read_input(digest(list(scope)), evidence["_evidence"]["key"])
            if raw is None or not raw.startswith(b"\xff\xd8\xff") or len(raw) > 8_000_000:
                return
            # The skeleton is drawn only on the exact preview that produced it.
            card["image"] = "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
        card["geometry"] = geometry
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, RuntimeError):
        logging.getLogger(__name__).warning("Stored pose evidence unavailable for this card")
