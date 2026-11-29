"""Reinstall a group worker in a disposable home with launchctl mocked."""

import plistlib
from pathlib import Path
from unittest.mock import MagicMock, patch

import install_group_queue as installer
import pytest


def test_reinstall_preserves_measured_allocation(tmp_path):
    services = tmp_path / "Library/LaunchAgents"
    services.mkdir(parents=True)
    base = "com.panderosystems.private-photo-library-"

    def config(service):
        return services / (base + service + ".plist")

    for service, args in (
        ("worker", ["python", "worker.py", "--rtx", "local-service"]),
        ("metrics", ["python", "metrics.py", "--metrics-host", "metrics-host"]),
    ):
        config(service).write_bytes(plistlib.dumps({"ProgramArguments": args}))

    root = tmp_path / "queue"
    root.mkdir()
    with (
        patch.object(Path, "home", return_value=tmp_path),
        patch.object(installer, "prepare_release", return_value=("test", root)),
        patch.object(installer.subprocess, "run", return_value=MagicMock(returncode=1)),
    ):
        initial = installer.install(root)
        assert (
            initial["mac_slots"],
            initial["rtx_slots"],
            initial["epochs"],
            initial["rtx_duty_percent"],
        ) == (3, 3, 1, 100)
        selected = installer.install(root, 3, 1, epochs=12, rtx_duty_percent=50)
        original = config("groups").read_bytes()
        assert installer.install(root) == selected
        assert config("groups").read_bytes() == original
        args = plistlib.loads(original)["ProgramArguments"]
        assert args[args.index("--rtx-duty-percent") + 1] == "50"
        for change in ({"mac_slots": 4}, {"epochs": 0}, {"rtx_duty_percent": 101}):
            with pytest.raises(ValueError):
                installer.install(root, **change)
            assert config("groups").read_bytes() == original
