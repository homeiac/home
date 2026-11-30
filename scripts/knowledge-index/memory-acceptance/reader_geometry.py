"""Join verified stored poses to private photo detail without running extraction."""
import base64
import hashlib
import importlib.util
import json
import logging
import sqlite3
import sys
import threading
from functools import lru_cache
from pathlib import Path
from types import ModuleType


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


# The producer owns all selection and provenance rules. Load the four stdlib-only
# read dependencies from one immutable, content-pinned package. In particular,
# do not import worker.py, which also exposes inference and queue operations.
PARTS = ("store", "source", "remote_import", "compatibility")
_module_lock = threading.Lock()


def bundle_sha(parts):
    return hashlib.sha256(b"".join(
        name.encode() + hashlib.sha256(parts[name]).digest() for name in PARTS
    )).hexdigest()


@lru_cache(maxsize=4)
def open_compatibility(directory, expected):
    paths = Path(directory)
    parts = {name: (paths / (name + ".py")).read_bytes() for name in PARTS}
    if bundle_sha(parts) != expected:
        raise ValueError("geometry selection adapter changed")
    package_name = "_photo_reader_geometry_" + expected
    with _module_lock:
        existing = sys.modules.get(package_name)
        if existing:
            return existing
        # Execute only the verified source bytes. Ignore any .pyc and unrelated
        # files on the import path, including optional producer CLI dependencies.
        package = ModuleType(package_name)
        package.__path__ = []
        sys.modules[package_name] = package
        try:
            for name in PARTS:
                identifier = package_name + "." + name
                mod = ModuleType(identifier)
                mod.__package__ = package_name
                mod.__file__ = str(paths / (name + ".py"))
                sys.modules[identifier] = mod
                exec(compile(parts[name], mod.__file__, "exec"), mod.__dict__)  # noqa: S102 - exact pinned module bytes
                setattr(package, name, mod)
        except BaseException:
            for name in PARTS:
                sys.modules.pop(package_name + "." + name, None)
            sys.modules.pop(package_name, None)
            raise
        return package


def registry_bytes(cfg):
    path = Path(cfg["store"]) / "compatibility.json"
    if path.is_symlink():
        raise ValueError("invalid geometry registry")
    with path.open("rb") as stream:
        raw = stream.read(1_000_001)
    if not 0 < len(raw) <= 1_000_000:
        raise ValueError("geometry registry extent")
    return raw


def stored_geometry(cfg, root, scope, asset, checksum, path, boxes, *, preview=False):
    """Read existing pose evidence and independently validate any named links."""
    pin = cfg.get("compatibility")
    if pin:
        pkg = open_compatibility(pin["directory"], pin["bundle_sha256"])
        source = pkg.source.Source(root)
        if (source.owner, source.library) != tuple(scope):
            return None
        # The producer's exact baseline has no dependency on admitting another
        # runtime. Refusal or removal of a variant must leave it accessible.
        first = source.current(asset)
        if (first is None or first["asset"] != asset or first["version"] != checksum
                or first["path"] != path or first["faces"] != boxes):
            return None
        digest = pkg.store.digest
        if first["scope"] != digest(list(scope)):
            return None
        store = pkg.store.Store(cfg["store"], lock_timeout=2)
        evidence = store.get(first["scope"], asset, checksum, cfg["profile"])
        meta = {"requested_profile": cfg["profile"], "selected_profile": cfg["profile"]}
        if evidence is None:
            raw_registry = registry_bytes(cfg)
            if hashlib.sha256(raw_registry).hexdigest() != pin["registry_sha256"]:
                raise ValueError("geometry admission registry changed")
            registry = pkg.remote_import.strict_json(raw_registry, 1_000_000)
            selected = pkg.compatibility.select_compatible(source, store, asset, cfg["profile"], registry)
            evidence = selected.get("evidence")
            meta = {k: selected[k] for k in (
                "requested_profile", "selected_profile", "compatibility_registry_sha256"
            )}
    else:
        # Deployed pre-registry readers can still consume their exact base profile.
        store, digest = open_store(cfg["adapter"], cfg["adapter_sha256"], cfg["store"])
        evidence = store.get(digest(list(scope)), asset, checksum, cfg["profile"])
        meta = {"requested_profile": cfg["profile"], "selected_profile": cfg["profile"]}
    if evidence is None:
        return None
    links = checked_links(cfg.get("reviews", {}).get(asset, {}), evidence, boxes, digest)
    bodies = []
    for body in evidence["bodies"]:
        points = {j["name"]: [j["x"], j["y"]] for j in body.get("joints") or [] if j["usable"]}
        if points:
            index = body["observation_index"]
            bodies.append({"index": index, "face": links.get(index), "points": points})
    image = None
    if preview and bodies:
        image = store.read_input(digest(list(scope)), evidence["_evidence"]["key"])
        if image is None or not image.startswith(b"\xff\xd8\xff") or len(image) > 8_000_000:
            return None
    if pin:
        # Compare the producer's independent current-access lookup with the card
        # snapshot after selection and input read. A matching path hash alone
        # cannot prove identical current file bytes. Render on retained input.
        current = source.current(asset)
        if (current is None or current["scope"] != digest(list(scope))
                or current["asset"] != asset or current["version"] != checksum
                or evidence["source_version"] != checksum or current["path"] != path
                or current["faces"] != boxes
                or ("compatibility_registry_sha256" in meta and registry_bytes(cfg) != raw_registry)):
            return None
    return {"bodies": bodies, "size": evidence["transform"]["inference_wh"], **meta}, image


def load(cfg, root, scope, asset, checksum, path, boxes, *, preview=False):
    """Withhold unavailable geometry while letting independent saved actions render."""
    try:
        return stored_geometry(cfg, root, scope, asset, checksum, path, boxes, preview=preview)
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, RuntimeError):
        logging.getLogger(__name__).warning("Stored pose evidence unavailable for this card")
        return None


def attach(card, root, scope, checksum, identity, path):
    """Render poses on the same retained input that produced them."""
    config = root / "reader-geometry.json"
    if not config.is_file():
        return
    cfg = json.loads(config.read_bytes())
    boxes = {fid: f["box"] for fid, f in identity.items()}
    result = load(cfg, root, scope, card["asset"], checksum, path, boxes, preview=True)
    if result is not None:
        card["geometry"], raw = result
        if raw:
            card["image"] = "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
