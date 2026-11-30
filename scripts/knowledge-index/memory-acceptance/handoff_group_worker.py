"""Stage a code-only group-worker release and hand it off at a natural queue lock boundary."""

import argparse
import fcntl
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import tempfile
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

LABEL = "com.panderosystems.private-photo-library-groups"
HANDOFF = LABEL + "-handoff"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic(path: Path, data: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def report(plan: Path, state: str) -> None:
    atomic(
        plan / "state.json", json.dumps({"state": state, "at": time.time()}).encode()
    )


def state(plan: Path) -> str:
    return json.loads((plan / "state.json").read_bytes())["state"]


@contextmanager
def locked(path: Path, wait: bool):
    with path.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        yield


def files(root: Path) -> dict[str, bytes]:
    """Snapshot executable inputs while ignoring interpreter caches."""
    result = {}
    for path in root.rglob("*"):
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if path.is_symlink():
            raise ValueError("Unexpected symlink in private worker release")
        if path.is_file():
            result[path.relative_to(root).as_posix()] = path.read_bytes()
    return result


def digest(content: dict[str, bytes]) -> str:
    inventory = {name: sha(data) for name, data in content.items()}
    return sha(json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode())


def services() -> Path:
    return Path.home() / "Library/LaunchAgents"


def preflight(executable: str, worker: str) -> None:
    """Import the staged dispatcher with its actual interpreter, without starting it."""
    subprocess.run(
        [executable, worker, "--help"],
        check=True,
        capture_output=True,
        timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )


def stage(root: Path, overlays: list[Path]) -> Path:
    """Copy the live group's exact tree plus explicit, reviewed module replacements."""
    changes = {p.name: p for p in [*overlays, Path(__file__)]}
    if any(p.suffix != ".py" for p in changes.values()):
        raise ValueError("Expected Python worker modules")
    previous = (services() / (LABEL + ".plist")).read_bytes()
    config = plistlib.loads(previous)
    args = config["ProgramArguments"]
    old = Path(args[1])
    releases = root / "reader-releases"
    if (
        config["Label"] != LABEL
        or old.name != "group_queue.py"
        or old.parent.name != "memory-acceptance"
        or old.parent.parent.parent != releases
        or Path(args[2]) != root
    ):
        raise ValueError("Unexpected current group worker")
    if loaded_args(LABEL) != args:
        raise ValueError("Loaded group job differs from its plist")
    observer = args.index("--observer") + 1
    old_observer = Path(args[observer]).relative_to(old.parent.parent)
    content = files(old.parent.parent)
    for name, path in changes.items():
        content["memory-acceptance/" + name] = path.read_bytes()
    revision = digest(content)
    release = releases / revision
    if not release.exists():
        temp = Path(tempfile.mkdtemp(prefix=".group-stage-", dir=releases))
        try:
            for name, data in content.items():
                target = temp / name
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic(target, data)
            temp.rename(release)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
    if digest(files(release)) != revision:
        raise ValueError("Staged release integrity check failed")
    args[1] = str(release / "memory-acceptance/group_queue.py")
    args[observer] = str(release / old_observer)
    preflight(args[0], args[1])
    replacement = plistlib.dumps(config)
    if replacement == previous:
        raise ValueError("Group worker already uses this release")
    plan = root / "group-worker-handoffs" / (revision + "-" + sha(previous)[:12])
    plan.mkdir(parents=True, exist_ok=True)
    with locked(plan / "prepare.lock", True):
        for name, data in (("previous.plist", previous), ("next.plist", replacement)):
            path = plan / name
            if path.exists() and path.read_bytes() != data:
                raise ValueError("Staged configuration differs")
            if not path.exists():
                atomic(path, data)
        if not (plan / "state.json").exists():
            report(plan, "staged")
    return plan


def domain() -> str:
    return "gui/" + str(os.getuid())


def loaded_args(label: str) -> list[str] | None:
    result = subprocess.run(
        ["launchctl", "print", domain() + "/" + label],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        if "could not find service" in result.stderr.lower():
            return None
        raise RuntimeError("Cannot inspect launchd registration")
    lines = result.stdout.splitlines()
    start = lines.index("\targuments = {") + 1
    return [s.strip() for s in lines[start : lines.index("\t}", start)]]


def bootout(label: str) -> None:
    subprocess.run(
        ["launchctl", "bootout", domain() + "/" + label], check=True, timeout=30
    )


def bootstrap(plist: Path) -> None:
    subprocess.run(
        ["launchctl", "bootstrap", domain(), str(plist)], check=True, timeout=30
    )


def apply(plan: Path, wait: bool = False, rollback: bool = False) -> str:
    """Never boot out a process that owns the group claim lock."""
    root = plan.parents[1]
    old = (plan / "previous.plist").read_bytes()
    new = (plan / "next.plist").read_bytes()
    old_args = plistlib.loads(old)["ProgramArguments"]
    new_args = plistlib.loads(new)["ProgramArguments"]
    revision = Path(new_args[1]).parents[1]
    if (
        revision.parent != root / "reader-releases"
        or plan.name != revision.name + "-" + sha(old)[:12]
        or digest(files(revision)) != revision.name
    ):
        raise ValueError("Release or handoff plan identity changed")
    expected = plistlib.loads(old)
    for index in (1, old_args.index("--observer") + 1):
        expected["ProgramArguments"][index] = str(
            revision / Path(old_args[index]).relative_to(Path(old_args[1]).parents[1])
        )
    if expected != plistlib.loads(new):
        raise ValueError("Code-only handoff would change the worker configuration")
    source, target, src_args, dst_args = (
        (new, old, new_args, old_args) if rollback else (old, new, old_args, new_args)
    )
    success = "rolled_back" if rollback else "active"
    transition = "rolling_back" if rollback else "switching"
    plist = services() / (LABEL + ".plist")
    activation = plan / "activation.lock"

    def settled():
        prior_state = state(plan)
        if prior_state in {"rolled_back", "failed_rolled_back"} and not rollback:
            return prior_state
        if plist.read_bytes() == target and loaded_args(LABEL) == dst_args:
            report(plan, success)
            return success
        return None

    with locked(activation, True):
        if result := settled():
            return result
    # Wait without holding the activation lock so a rollback of a pending
    # handoff can cancel it immediately, without waiting for an active photo.
    with ExitStack() as held:
        try:
            held.enter_context(locked(root / "group-activity.lock", wait))
        except BlockingIOError:
            return "awaiting_natural_exit"
        held.enter_context(locked(activation, True))
        if result := settled():
            return result
        current = plist.read_bytes()
        live = loaded_args(LABEL)
        if (current != source or live != src_args) and (
            state(plan) != transition
            or current not in (source, target)
            or live not in (None, src_args, dst_args)
        ):
            raise RuntimeError("Deployment changed outside this handoff")
        report(plan, transition)
        try:
            if live is not None:
                bootout(LABEL)
            atomic(plist, target)
            bootstrap(plist)
            if loaded_args(LABEL) != dst_args:
                raise RuntimeError("New worker registration did not match")
        except Exception:
            active = loaded_args(LABEL)
            if active == dst_args:
                bootout(LABEL)
            elif active not in (None, src_args):
                raise RuntimeError("Unexpected registration during rollback")
            atomic(plist, source)
            if loaded_args(LABEL) is None:
                bootstrap(plist)
            if loaded_args(LABEL) != src_args:
                raise RuntimeError("Rollback registration did not match")
            report(plan, "failed_rolled_back" if not rollback else "active")
            held.close()
            kickstart()
            raise
        report(plan, success)
    kickstart()
    return success


def kickstart() -> None:
    # RunAtLoad may have seen our lock and exited. Never use -k to replace
    # an already-running baseline worker.
    subprocess.run(
        ["launchctl", "kickstart", domain() + "/" + LABEL], check=True, timeout=20
    )


def schedule(plan: Path) -> str:
    """Persist one waiting launchd helper, with no model client or queue claims."""
    config = plistlib.loads((plan / "next.plist").read_bytes())
    exe, worker = config["ProgramArguments"][:2]
    script = Path(worker).with_name("handoff_group_worker.py")
    args = [exe, str(script), "apply", str(plan), "--wait"]
    plist = services() / (HANDOFF + ".plist")
    data = plistlib.dumps(
        {
            "Label": HANDOFF,
            "ProgramArguments": args,
            "RunAtLoad": True,
            "StandardOutPath": str(plan / "handoff.log"),
            "StandardErrorPath": str(plan / "handoff.log"),
        }
    )
    loaded = loaded_args(HANDOFF)
    if loaded != args and loaded is not None:
        prior_plan = Path(loaded[-2])
        if not prior_plan.is_relative_to(plan.parent) or state(prior_plan) not in {
            "active",
            "rolled_back",
            "failed_rolled_back",
        }:
            raise ValueError("Another unresolved group-worker handoff is registered")
        bootout(HANDOFF)
    if loaded != args:
        atomic(plist, data)
        bootstrap(plist)
    if plist.read_bytes() != data or loaded_args(HANDOFF) != args:
        raise RuntimeError("Pending handoff registration did not match")
    return state(plan)


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    build = commands.add_parser("stage")
    build.add_argument("root", type=Path)
    build.add_argument("overlays", nargs="+", type=Path)
    for name in ("apply", "schedule", "rollback"):
        sub = commands.add_parser(name)
        sub.add_argument("plan", type=Path)
        if name != "schedule":
            sub.add_argument("--wait", action="store_true")
    args = parser.parse_args()
    if args.cmd == "stage":
        print(stage(args.root.resolve(), args.overlays))
    elif args.cmd == "schedule":
        print(schedule(args.plan.resolve()))
    else:
        print(apply(args.plan.resolve(), args.wait, args.cmd == "rollback"))


if __name__ == "__main__":
    main()
