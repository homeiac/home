"""Install only the group worker and its metrics reporter using the household photo pool."""

import argparse
import json
import os
import plistlib
import subprocess
from pathlib import Path

from install_library_reader import prepare_release
from review_openlabel import atomic_page


def previous_option(args, flag, default):
    """Keep the deployed setting on a reporter or code-only reinstall."""
    return int(args[args.index(flag) + 1]) if flag in args else default


def install(
    root, mac_slots=None, rtx_slots=None, *, epochs=None, rtx_duty_percent=None
):
    services = Path.home() / "Library/LaunchAgents"
    prefix = "com.panderosystems.private-photo-library-"
    group_plist = services / (prefix + "groups.plist")
    prior = (
        plistlib.loads(group_plist.read_bytes())["ProgramArguments"]
        if group_plist.exists()
        else []
    )
    if mac_slots is None:
        mac_slots = previous_option(prior, "--mac-slots", 3)
    if rtx_slots is None:
        rtx_slots = previous_option(prior, "--rtx-slots", 3)
    if epochs is None:
        epochs = previous_option(prior, "--epochs", 1)
    if rtx_duty_percent is None:
        rtx_duty_percent = previous_option(prior, "--rtx-duty-percent", 100)
    if not (0 <= mac_slots <= 3 and 0 <= rtx_slots <= 3 and mac_slots + rtx_slots):
        raise ValueError("Invalid group allocation")
    if type(epochs) is not int or not 1 <= epochs <= 12:
        raise ValueError("Invalid maintenance epoch count")
    if type(rtx_duty_percent) is not int or not 1 <= rtx_duty_percent <= 100:
        raise ValueError("Invalid RTX duty percent")
    worker = plistlib.loads((services / (prefix + "worker.plist")).read_bytes())
    metrics = plistlib.loads((services / (prefix + "metrics.plist")).read_bytes())

    def argument(config, option):
        args = config["ProgramArguments"]
        return args[args.index(option) + 1]

    revision, source = prepare_release(root, shared_observer=True)
    target = f"gui/{os.getuid()}"
    for short, args in [
        (
            "groups",
            [
                "--rtx",
                argument(worker, "--rtx"),
                "--mac-slots",
                str(mac_slots),
                "--rtx-slots",
                str(rtx_slots),
                "--rtx-duty-percent",
                str(rtx_duty_percent),
                "--epochs",
                str(epochs),
                "--observer",
                str(source.parent / "perf/observe-shared-workloads.py"),
            ],
        ),
        ("group-metrics", ["--metrics-host", argument(metrics, "--metrics-host")]),
    ]:
        label = prefix + short
        config = dict(
            metrics,
            Label=label,
            RunAtLoad=True,
            StartInterval=60,
            ProgramArguments=[
                worker["ProgramArguments"][0],
                str(source / "group_queue.py"),
                str(root),
                *args,
            ],
            StandardOutPath=str(root / (short + ".log")),
            StandardErrorPath=str(root / (short + ".log")),
        )
        plist = services / (label + ".plist")
        payload = plistlib.dumps(config)
        loaded = (
            subprocess.run(
                ["launchctl", "print", target + "/" + label],
                check=False,
                capture_output=True,
            ).returncode
            == 0
        )
        if loaded and plist.read_bytes() == payload:
            continue
        if loaded:
            subprocess.run(["launchctl", "bootout", target + "/" + label], check=True)
        atomic_page(plist, payload.decode())
        subprocess.run(["launchctl", "bootstrap", target, str(plist)], check=True)
    return {
        "release": revision,
        "mac_slots": mac_slots,
        "rtx_slots": rtx_slots,
        "epochs": epochs,
        "rtx_duty_percent": rtx_duty_percent,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--mac-slots", type=int)
    parser.add_argument("--rtx-slots", type=int)
    parser.add_argument(
        "--epochs", type=int, help="inventory refresh intervals per dispatch (1–12)"
    )
    parser.add_argument("--rtx-duty-percent", type=int)
    args = parser.parse_args()
    os.umask(0o077)
    print(
        json.dumps(
            install(
                args.root,
                args.mac_slots,
                args.rtx_slots,
                epochs=args.epochs,
                rtx_duty_percent=args.rtx_duty_percent,
            )
        )
    )
