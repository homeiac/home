#!/usr/bin/env python3
"""Verify archived public source integrity and synthetic request contracts."""
import hashlib
import json
import pathlib
import time

ROOT = pathlib.Path(__file__).resolve().parent

def main() -> None:
    """Check source hashes and exact endpoint permission/schema declarations."""
    entries = json.loads((ROOT / "primary-sources.json").read_text())
    for entry in entries:
        assert hashlib.sha256((ROOT / entry["path"]).read_bytes()).hexdigest() == entry["sha256"]
    spec = json.loads((ROOT / "upstream/open-api/immich-openapi-specs.json").read_text())
    checks = [
        ("/search/metadata", "post", "asset.read"),
        ("/search/smart", "post", "asset.read"),
        ("/search/statistics", "post", "asset.statistics"),
        ("/search/person", "get", "person.read"),
        ("/tags", "get", "tag.read"),
        ("/api-keys", "post", "apiKey.create"),
    ]
    for route, method, permission in checks:
        assert spec["paths"][route][method]["x-immich-permission"] == permission
    schemas = spec["components"]["schemas"]
    assert "or" in schemas["SearchFilter"]["properties"]
    assert "or" not in schemas["SearchFilterBranch"]["properties"]
    assert "cursor" in schemas["MetadataSearchDto"]["properties"]
    assert "cursor" not in schemas["SmartSearchDto"]["properties"]
    report = (ROOT.parent / "research.md").read_text()
    matrix = report.split("## Capability matrix", 1)[1].split("Negative comparisons", 1)[0]
    capabilities = sum(line.startswith("| ") for line in matrix.splitlines()) - 2
    result = {
        "verified_at_ns": time.time_ns(), "result": "pass",
        "source_hashes_checked": len(entries), "endpoint_permissions_checked": len(checks),
        "documented_search_capabilities": capabilities, "production_mutations": 0,
        "live_search_probe_count": 0,
        "first_work_at_ns": None,
        "timing_note": "First research tool invocation was not timestamped locally; do not backdate it from source retrieval. No claim of a measured 600-second comparison window.",
        "first_archived_source_at_ns": min(entry["retrieved_at_ns"] for entry in entries),
    }
    (ROOT / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))

if __name__ == "__main__":
    main()
