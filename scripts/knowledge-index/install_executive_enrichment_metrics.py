"""Install only the recurring aggregate enrichment reporter; no worker changes."""

import argparse
import hashlib
import os
import plistlib
import subprocess
import tempfile
from pathlib import Path

LABEL = "com.panderosystems.photo-executive-enrichment-metrics"
GROUP = "com.panderosystems.private-photo-library-group-metrics"
PET = "com.panderosystems.waffles-worker"


def install(root: Path) -> dict:
    os.umask(0o077)
    services = Path.home() / "Library/LaunchAgents"
    group = plistlib.loads((services / (GROUP + ".plist")).read_bytes())[
        "ProgramArguments"
    ]
    dest = group[group.index("--metrics-host") + 1]
    pet = plistlib.loads((services / (PET + ".plist")).read_bytes())["ProgramArguments"]
    python = next(a for a in pet if Path(a).name in ("python", "python3"))
    subprocess.run([python, "-c", "import psutil"], check=True, timeout=5)
    here = Path(__file__).resolve().parent
    files = [
        here / "executive_enrichment_metrics.py",
        here / "photo-stage-metrics.py",
        here.parent / "immich-pet-tagger/mac_observation.py",
    ]
    payloads = {f.name: f.read_bytes() for f in files}
    digest = hashlib.sha256(
        b"".join(n.encode() + v for n, v in sorted(payloads.items()))
    ).hexdigest()
    release = root / "executive-metrics" / digest
    release.mkdir(parents=True, exist_ok=True)
    for name, value in payloads.items():
        path = release / name
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(value)
        if path.read_bytes() != value:
            raise ValueError("Immutable metrics release differs")
    plist = services / (LABEL + ".plist")
    config = plistlib.dumps(
        {
            "Label": LABEL,
            "ProgramArguments": [
                python,
                str(release / files[0].name),
                str(root),
                "--metrics-host",
                dest,
            ],
            "RunAtLoad": True,
            "StartInterval": 30,
            "ProcessType": "Background",
            "StandardOutPath": str(release / "report.log"),
            "StandardErrorPath": str(release / "report.log"),
        }
    )
    domain = f"gui/{os.getuid()}"
    loaded = (
        subprocess.run(
            ["launchctl", "print", domain + "/" + LABEL],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )
    if not plist.exists() or plist.read_bytes() != config or not loaded:
        if loaded:
            subprocess.run(["launchctl", "bootout", domain + "/" + LABEL], check=True)
        with tempfile.NamedTemporaryFile(dir=services, delete=False) as stream:
            stream.write(config)
        os.replace(stream.name, plist)
        subprocess.run(["launchctl", "bootstrap", domain, str(plist)], check=True)
    return {
        "release": digest,
        "label": LABEL,
        "interval_seconds": 30,
        "workload_changes": 0,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    print(install(p.parse_args().root.resolve()))
