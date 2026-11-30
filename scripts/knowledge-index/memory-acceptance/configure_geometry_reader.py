"""Install the four content-verified producer read modules and pin the admission registry."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from reader_geometry import PARTS, bundle_sha, open_compatibility, registry_bytes


def configure(root: Path, repo: Path, commit: str) -> dict:
    """Prepare immutable code before enabling the reader, leaving workers untouched."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("specify the full producer commit")
    config = root / "reader-geometry.json"
    original = config.read_bytes()
    cfg = json.loads(original)
    prefix = commit + ":scripts/knowledge-index/photo_geometry/"
    parts = {
        name: subprocess.check_output(
            ["git", "-C", str(repo), "show", prefix + name + ".py"]
        )
        for name in PARTS
    }
    sha = bundle_sha(parts)
    release = root / "geometry-read-adapters" / sha
    release.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name, data in parts.items():
        path = release / (name + ".py")
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        if path.read_bytes() != data:
            raise ValueError("immutable geometry read adapter differs")
    api = open_compatibility(str(release), sha)
    raw = registry_bytes(cfg)
    registry = api.remote_import.strict_json(raw, 1_000_000)
    base, variants = api.compatibility.validate_registry(registry)
    if base != cfg["profile"]:
        raise ValueError("registry base differs from configured profile")
    cfg["compatibility"] = {
        "directory": str(release),
        "commit": commit,
        "bundle_sha256": sha,
        "registry_sha256": hashlib.sha256(raw).hexdigest(),
    }
    # Preserve the entire previous config, including private review bindings.
    if cfg != json.loads(original):
        backup = release / (
            "previous-" + hashlib.sha256(original).hexdigest() + ".json"
        )
        api.store.atomic(backup, original)
        if config.read_bytes() != original or registry_bytes(cfg) != raw:
            raise ValueError("geometry reader configuration changed during preparation")
        api.store.atomic(config, json.dumps(cfg, indent=2).encode())
    return {
        "producer_commit": commit,
        "requested_profile": base,
        "variants": len(variants),
        "adapter_sha256": sha,
        "registry_sha256": cfg["compatibility"]["registry_sha256"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("repo", type=Path)
    parser.add_argument("commit")
    args = parser.parse_args()
    os.umask(0o077)
    print(json.dumps(configure(args.root, args.repo, args.commit), sort_keys=True))
