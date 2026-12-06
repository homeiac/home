#!/usr/bin/env python3
"""Deploy an immutable reader release through the existing Piglet host connection."""

import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "server-migration"))
from start_handoff import ssh

REMOTE = HERE / "install_release.py"


def main() -> None:
    """Upload only the service project and install its own systemd units."""
    files = [HERE / "pyproject.toml", HERE / "poetry.lock", *sorted(
        (HERE / "video_summary_service").glob("*.py")), *sorted((HERE / "systemd").glob("video-summary.*"))]
    contents = {str(file.relative_to(HERE)): file.read_text() for file in files}
    digest = hashlib.sha256(json.dumps(contents, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    command = ssh("pumped-piglet") + [shlex.join(["/usr/bin/python3", "-c", REMOTE.read_text()])]
    subprocess.run(command, text=True, input=json.dumps({"release": digest, "files": contents}),
                   check=True, timeout=90)


if __name__ == "__main__":
    main()
