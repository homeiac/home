#!/usr/bin/env python3
"""Archive public, version-pinned search contracts without accessing private media."""
import hashlib
import json
import pathlib
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
BASE = "https://raw.githubusercontent.com/immich-app/immich/v3.4.2/"
PATHS = [
    "server/src/controllers/search.controller.ts",
    "server/src/controllers/api-key.controller.ts",
    "server/src/controllers/tag.controller.ts",
    "server/src/dtos/search.dto.ts",
    "server/src/dtos/api-key.dto.ts",
    "server/src/services/search.service.ts",
    "server/src/services/api-key.service.ts",
    "server/src/services/smart-info.service.ts",
    "server/src/repositories/search.repository.ts",
    "server/src/utils/search-filter.ts",
    "server/src/utils/database.ts",
    "server/src/middleware/auth.guard.ts",
    "server/src/enum.ts",
    "open-api/immich-openapi-specs.json",
]

def main() -> None:
    """Download public source files and record exact retrieval hashes."""
    entries = []
    for source in PATHS:
        url = BASE + source
        body = urllib.request.urlopen(url, timeout=30).read()
        path = ROOT / "upstream" / source
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        entries.append({"url": url, "path": str(path.relative_to(ROOT)),
                        "sha256": hashlib.sha256(body).hexdigest(),
                        "retrieved_at_ns": time.time_ns()})
    (ROOT / "primary-sources.json").write_text(json.dumps(entries, indent=2) + "\n")
    print(json.dumps({"archived_public_files": len(entries)}))

if __name__ == "__main__":
    main()
