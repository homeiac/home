"""Install a content-addressed release and switch only the summary socket/service."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path("/var/lib/household-video/coordinator-v1/video-summary-api")
UNITS = Path("/etc/systemd/system")
SERVICE = "video-summary.service"
SOCKET = "video-summary.socket"


def atomic_write(path: Path, data: bytes) -> None:
    """Commit a complete file with a rename and directory sync."""
    fd, name = tempfile.mkstemp(dir=path.parent, prefix="." + path.name)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fchmod(output.fileno(), 0o644)
            os.fsync(output.fileno())
        os.replace(name, path)
        parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        Path(name).unlink(missing_ok=True)


def systemctl(*args: str) -> None:
    """Apply the requested operation to the service's own units."""
    subprocess.run(["systemctl", *args], check=True, timeout=20, stdout=sys.stderr)


def install(packet: dict) -> dict:
    """Install, probe by Unix socket, and restore the previous units on failure."""
    files = packet["files"]
    release = packet["release"]
    if release != hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest():
        raise ValueError("release_digest_mismatch")
    root = ROOT / "releases" / release
    for name, content in files.items():
        if not re.fullmatch(r"(video_summary_service/[a-z_]+\.py|systemd/video-summary\.(socket|service)|pyproject\.toml|poetry\.lock)", name):
            raise ValueError("unexpected_release_file")
        path = root / name
        path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        raw = content.encode()
        if not path.exists():
            atomic_write(path, raw)
        elif path.read_bytes() != raw:
            raise ValueError("immutable_release_conflict")

    next_units = {name: (root / "systemd" / name).read_text().replace("@RELEASE@", str(root)).encode()
                  for name in (SOCKET, SERVICE)}
    previous = {name: (UNITS / name).read_bytes() if (UNITS / name).is_file() else None for name in next_units}
    changed = [name for name, data in next_units.items() if previous[name] != data]
    if previous[SOCKET] is not None and SOCKET in changed:
        raise ValueError("existing_socket_definition_differs")
    try:
        for name in changed:
            atomic_write(UNITS / name, next_units[name])
        if changed:
            systemctl("daemon-reload")
        if previous[SOCKET] is None:
            systemctl("enable", "--now", SOCKET)
        else:
            systemctl("start", SOCKET)
        if previous[SERVICE] is not None and SERVICE in changed:
            systemctl("try-restart", SERVICE)
        raw = subprocess.check_output(["curl", "--silent", "--show-error", "--fail", "--max-time", "15",
                                       "--unix-socket", "/run/video-summary.sock", "http://localhost/healthz"],
                                      timeout=17)
        health = json.loads(raw)
        if health != {"status": "ok", "api_version": 1}:
            raise ValueError("unexpected_health_response")
    except BaseException:
        if previous[SOCKET] is None and SOCKET in changed:
            systemctl("disable", "--now", SOCKET)
            systemctl("stop", SERVICE)
        for name in changed:
            if previous[name] is None:
                (UNITS / name).unlink(missing_ok=True)
            else:
                atomic_write(UNITS / name, previous[name])
        if changed:
            systemctl("daemon-reload")
        if previous[SERVICE] is not None and SERVICE in changed:
            systemctl("try-restart", SERVICE)
        raise
    return {"release": release, "root": str(root), "health": health}


if __name__ == "__main__":
    print(json.dumps(install(json.load(sys.stdin))))
