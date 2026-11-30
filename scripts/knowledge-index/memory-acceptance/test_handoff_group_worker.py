"""Exercise the release boundary with real file locks and isolated launchd state."""

import plistlib
from pathlib import Path
from unittest.mock import patch

import handoff_group_worker as h
import pytest


@pytest.fixture
def deployed(tmp_path, monkeypatch):
    root = tmp_path / "checkpoint"
    agentdir = tmp_path / "agents"
    agentdir.mkdir()
    prior = root / "reader-releases" / "prior"
    worker = prior / "memory-acceptance" / "group_queue.py"
    observer = prior / "perf" / "observe.py"
    for path in (worker, observer):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("print('previous')")
    source = tmp_path / "group_queue.py"
    source.write_text("print('revised')")
    args = [
        "python",
        str(worker),
        str(root),
        "--mac-slots",
        "3",
        "--rtx-slots",
        "3",
        "--observer",
        str(observer),
        "--epochs",
        "12",
    ]
    current = agentdir / (h.LABEL + ".plist")
    current.write_bytes(
        plistlib.dumps(
            {"Label": h.LABEL, "ProgramArguments": args, "StartInterval": 60}
        )
    )
    live = {h.LABEL: args}
    events = []
    monkeypatch.setattr(h, "services", lambda: agentdir)
    monkeypatch.setattr(h, "loaded_args", live.get)

    def bootout(label):
        events.append(("out", label))
        del live[label]

    def bootstrap(plist):
        config = plistlib.loads(plist.read_bytes())
        events.append(("in", config["Label"]))
        live[config["Label"]] = config["ProgramArguments"]

    monkeypatch.setattr(h, "bootout", bootout)
    monkeypatch.setattr(h, "bootstrap", bootstrap)
    monkeypatch.setattr(
        h.subprocess, "run", lambda *a, **k: events.append(("kick", a[0]))
    )
    monkeypatch.setattr(h, "preflight", lambda executable, worker: None)
    plan = h.stage(root, [source])
    return root, plan, current, live, events


def test_fenced_switch_then_repeated_operation_and_rollback(deployed):
    root, plan, plist, live, events = deployed
    original = plist.read_bytes()
    with h.locked(root / "group-activity.lock", False):
        assert h.apply(plan) == "awaiting_natural_exit"
        assert events == [] and plist.read_bytes() == original
    assert h.apply(plan) == "active"
    assert events[0] == ("out", h.LABEL)
    args = live[h.LABEL]
    assert (
        args[3:7] == ["--mac-slots", "3", "--rtx-slots", "3"]
        and "--rtx-duty-percent" not in args
    )
    assert Path(args[1]).read_text() == "print('revised')"
    assert Path(args[args.index("--observer") + 1]).read_text() == "print('previous')"
    count = len(events)
    assert h.apply(plan) == "active" and len(events) == count
    assert h.apply(plan, rollback=True) == "rolled_back"
    assert plist.read_bytes() == original
    assert (
        h.apply(plan) == "rolled_back"
    )  # a reboot cannot revive the discarded revision


def test_failed_bootstrap_restores_exact_old_job(deployed):
    _, plan, plist, live, _ = deployed
    original = plist.read_bytes()
    fn = h.bootstrap

    def boot(path):
        if path.read_bytes() != original:
            raise RuntimeError("injected bootstrap failure")
        fn(path)

    with patch.object(h, "bootstrap", boot), pytest.raises(
        RuntimeError, match="injected"
    ):
        h.apply(plan)
    assert plist.read_bytes() == original
    assert live[h.LABEL] == plistlib.loads(original)["ProgramArguments"]
    assert h.state(plan) == "failed_rolled_back"


def test_external_config_and_tampered_release_refused(deployed):
    _, plan, plist, _, events = deployed
    original = plist.read_bytes()
    cfg = plistlib.loads(original)
    cfg["StartInterval"] = 90
    plist.write_bytes(plistlib.dumps(cfg))
    with pytest.raises(RuntimeError, match="outside"):
        h.apply(plan)
    assert events == []
    plist.write_bytes(original)
    worker = Path(
        plistlib.loads((plan / "next.plist").read_bytes())["ProgramArguments"][1]
    )
    worker.write_text("changed after staging")
    with pytest.raises(ValueError, match="integrity|identity"):
        h.apply(plan)
    assert events == []


def test_pending_registration_does_not_actuate_worker(deployed):
    _, plan, _, live, events = deployed
    assert h.schedule(plan) == "staged"
    assert live[h.HANDOFF][-2:] == [str(plan), "--wait"]
    assert events == [("in", h.HANDOFF)]
    assert h.schedule(plan) == "staged"
    assert len(events) == 1


def test_recover_interrupted_switch(deployed):
    _, plan, plist, live, _ = deployed
    del live[h.LABEL]
    h.report(plan, "switching")
    plist.write_bytes((plan / "next.plist").read_bytes())
    assert h.apply(plan) == "active"
    assert live[h.LABEL] == plistlib.loads(plist.read_bytes())["ProgramArguments"]


def test_cancel_pending_before_natural_exit(deployed):
    root, plan, _, live, events = deployed
    old_args = live[h.LABEL]
    with h.locked(root / "group-activity.lock", False):
        assert h.apply(plan) == "awaiting_natural_exit"
        assert h.apply(plan, rollback=True) == "rolled_back"
    assert h.apply(plan) == "rolled_back"
    assert live[h.LABEL] == old_args and not events
