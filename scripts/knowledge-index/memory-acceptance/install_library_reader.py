"""Install a hashed private reader release, preserving a rollback and worker policy."""

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def prepare_release(root: Path, *, shared_observer=False):
    here = Path(__file__).resolve().parent
    inputs = sorted(
        p
        for p in here.iterdir()
        if p.suffix in {".py", ".html", ".js", ".css"}
        and not p.name.startswith("test_")
    )
    inputs.extend(
        here.parent / name
        for name in ("life-stage-claims.py", "photo-stage-metrics.py")
    )
    inputs.extend(
        here.parent / "enrichers" / name
        for name in ("media_summary.py", "pipeline_metrics.py", "summary_cache.py")
    )
    if shared_observer:
        inputs.extend(
            here.parents[1] / "perf" / name
            for name in (
                "observe-shared-workloads.py",
                "shared-workload-observers.json",
            )
        )
    revision = hashlib.sha256(
        b"".join(p.name.encode() + p.read_bytes() for p in inputs)
    ).hexdigest()
    release = root / "reader-releases" / revision
    source = release / "memory-acceptance"
    os.umask(0o077)
    source.mkdir(parents=True, exist_ok=True)
    for path in inputs:
        target = (
            release / path.parent.name / path.name
            if path.parent.name in {"enrichers", "perf"}
            else release / path.name
            if path.parent == here.parent
            else source / path.name
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != path.read_bytes():
            raise ValueError("Immutable reader release differs")
        if not target.exists():
            shutil.copyfile(path, target)
    return revision, source


def install(
    root: Path, pilot: Path, reader_only: bool = False, age_pipeline: bool = False
) -> dict:
    revision, source = prepare_release(root)
    label = "com.panderosystems.private-photo-library-review"
    plist = Path.home() / "Library/LaunchAgents" / (label + ".plist")
    previous = plist.read_bytes()
    backup = root / "reader-releases" / ("rollback-" + str(time.time_ns()) + ".plist")
    backup.write_bytes(previous)
    config = plistlib.loads(previous)
    python = config["ProgramArguments"][0]
    config["ProgramArguments"] = [python, str(source / "library_review.py"), str(root)]
    target = "gui/" + str(os.getuid())
    subprocess.run(["launchctl", "bootout", target + "/" + label], check=True)
    try:
        plist.write_bytes(plistlib.dumps(config))
        subprocess.run(["launchctl", "bootstrap", target, str(plist)], check=True)
        deadline = time.monotonic() + 20
        while True:
            try:
                urlopen("http://127.0.0.1:19482/", timeout=1).close()
                raise ValueError("Reader unexpectedly omitted authentication")
            except HTTPError as error:
                if error.code == 403:
                    break
                raise
            except URLError:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Reader did not become ready")
                time.sleep(0.1)
    except BaseException:
        subprocess.run(
            ["launchctl", "bootout", target + "/" + label],
            capture_output=True,
            check=False,
        )
        plist.write_bytes(previous)
        subprocess.run(["launchctl", "bootstrap", target, str(plist)], check=True)
        raise
    if reader_only:
        result = {
            "reader_release": revision,
            "rollback_plist": str(backup),
            "background_workers_changed": False,
            "reader_inference_calls": 0,
        }
        (root / "reader-release.json").write_text(json.dumps(result, indent=2))
        return result
    # Names refresh independently of saved inference and survive reboot.
    identity_label = "com.panderosystems.private-photo-library-identity"
    identity = dict(
        config,
        Label=identity_label,
        RunAtLoad=True,
        StartInterval=300,
        ProgramArguments=[
            python,
            str(source / "refresh_library_identity.py"),
            str(root),
            "--pilot",
            str(pilot),
        ],
        StandardOutPath=str(root / "identity.log"),
        StandardErrorPath=str(root / "identity.log"),
    )
    identity_plist = plist.with_name(identity_label + ".plist")
    loaded = (
        subprocess.run(
            ["launchctl", "print", target + "/" + identity_label],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    )
    if loaded:
        subprocess.run(
            ["launchctl", "bootout", target + "/" + identity_label], check=True
        )
    identity_plist.write_bytes(plistlib.dumps(identity))
    subprocess.run(["launchctl", "bootstrap", target, str(identity_plist)], check=True)
    if age_pipeline:
        # Refresh age evidence separately so source-header I/O never delays serving new identities.
        capture_label = "com.panderosystems.private-photo-library-age-evidence"
        capture_plist = plist.with_name(capture_label + ".plist")
        capture = dict(
            identity,
            Label=capture_label,
            RunAtLoad=False,
            StartInterval=3600,
            ProgramArguments=[python, str(source / "age_capture_source.py"), str(root)],
            StandardOutPath=str(root / "age-capture.log"),
            StandardErrorPath=str(root / "age-capture.log"),
        )
        if (
            subprocess.run(
                ["launchctl", "print", target + "/" + capture_label],
                capture_output=True,
                check=False,
            ).returncode
            == 0
        ):
            subprocess.run(
                ["launchctl", "bootout", target + "/" + capture_label], check=True
            )
        capture_plist.write_bytes(plistlib.dumps(capture))
        subprocess.run(
            ["launchctl", "bootstrap", target, str(capture_plist)], check=True
        )
        result = {
            "reader_release": revision,
            "rollback_plist": str(backup),
            "identity_refresh_seconds": 300,
            "age_evidence_refresh_seconds": 3600,
            "inference_workers_changed": False,
        }
        (root / "reader-release.json").write_text(json.dumps(result, indent=2))
        return result
    participant_label = "com.panderosystems.private-photo-library-participants"
    participant = dict(
        config,
        Label=participant_label,
        RunAtLoad=True,
        StartInterval=300,
        ProgramArguments=[
            python,
            str(source / "link_library_participants.py"),
            str(root),
            "--all",
        ],
        StandardOutPath=str(root / "participants.log"),
        StandardErrorPath=str(root / "participants.log"),
    )
    participant_plist = plist.with_name(participant_label + ".plist")
    if (
        subprocess.run(
            ["launchctl", "print", target + "/" + participant_label],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    ):
        subprocess.run(
            ["launchctl", "bootout", target + "/" + participant_label], check=True
        )
    participant_plist.write_bytes(plistlib.dumps(participant))
    subprocess.run(
        ["launchctl", "bootstrap", target, str(participant_plist)], check=True
    )
    metrics_label = "com.panderosystems.private-photo-library-metrics"
    metrics_plist = plist.with_name(metrics_label + ".plist")
    metrics_config = plistlib.loads(metrics_plist.read_bytes())
    metrics_config["ProgramArguments"][1] = str(source / "library_services.py")
    if (
        subprocess.run(
            ["launchctl", "print", target + "/" + metrics_label],
            capture_output=True,
            check=False,
        ).returncode
        == 0
    ):
        subprocess.run(
            ["launchctl", "bootout", target + "/" + metrics_label], check=True
        )
    metrics_plist.write_bytes(plistlib.dumps(metrics_config))
    subprocess.run(["launchctl", "bootstrap", target, str(metrics_plist)], check=True)
    result = {
        "reader_release": revision,
        "rollback_plist": str(backup),
        "identity_refresh_seconds": 300,
        "worker_policy_changed": False,
        "reader_inference_calls": 0,
        "participant_queue": "one serial existing Mac context; resumes after reboot",
    }
    (root / "reader-release.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--reader-only", action="store_true")
    parser.add_argument(
        "--age-pipeline",
        action="store_true",
        help="Update only reader, identity and age evidence services",
    )
    args = parser.parse_args()
    print(
        json.dumps(install(args.root, args.pilot, args.reader_only, args.age_pipeline))
    )
