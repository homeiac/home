#!/usr/bin/env python3
"""Exercise maintenance guards with fixtures and mocked SSH, without host writes."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "gitops/clusters/homelab/infrastructure/still-fawn-mirror/deploy"
SCRIPTS = DEPLOY / "scripts"
SOURCE = "/dev/disk/by-id/ata-T-FORCE_2TB_TPBF2509220070101290-part3"
TARGET = "/dev/disk/by-id/ata-REPLACEMENT_NEW123"


class MirrorGuards(unittest.TestCase):
    """Check refusal paths and the rendered GitOps execution contract."""

    def pool_check(self, mode: str, rows: str, scan: str = "none requested") -> int:
        """Run the actual embedded validator against a supplied zpool fixture."""
        script = (SCRIPTS / "restore-mirror.sh").read_text()
        code = script.split("| python3 -c '\n", 1)[1].split("\n' \"$mode\"", 1)[0]
        status = (
            f"pool: rpool\nstate: ONLINE\nscan: {scan}\nconfig:\n"
            f" NAME STATE READ WRITE CKSUM\n{rows}\nerrors: No known data errors\n"
        )
        return subprocess.run(
            ["python3", "-c", code, mode, SOURCE, TARGET],
            input=status, text=True, capture_output=True, check=False,
        ).returncode

    def test_single_survivor_can_plan(self) -> None:
        self.assertEqual(self.pool_check("plan", f"rpool ONLINE 0 0 0\n{SOURCE} ONLINE 0 0 0"), 0)

    def test_signature_probe_fails_closed(self) -> None:
        script = (SCRIPTS / "restore-mirror.sh").read_text()
        function = "check_no_signatures() {" + script.split("check_no_signatures() {", 1)[1].split("\n}", 1)[0] + "\n}"
        for output, status, expected in (("", 0, 0), ("ext4", 0, 1), ("", 1, 1)):
            with self.subTest(output=output, status=status):
                with tempfile.TemporaryDirectory() as directory:
                    fake = Path(directory) / "wipefs"
                    fake.write_text('#!/bin/sh\n[ "$1 $2 $3 $4" = "--no-act --noheadings --output TYPE" ] || exit 2\nprintf "%s" "$PROBE_OUTPUT"\nexit "$PROBE_STATUS"\n')
                    fake.chmod(0o700)
                    env = dict(os.environ, PATH=f"{directory}:{os.environ['PATH']}", PROBE_OUTPUT=output, PROBE_STATUS=str(status))
                    result = subprocess.run(["bash", "-c", "set -euo pipefail\nfail() { exit 1; }\n" + function + "\ncheck_no_signatures /dev/mock"], env=env, capture_output=True, check=False)
                    self.assertEqual(result.returncode, expected)

    def test_existing_mirror_cannot_be_restored_again(self) -> None:
        rows = f"rpool ONLINE 0 0 0\nmirror-0 ONLINE 0 0 0\n{SOURCE} ONLINE 0 0 0\n{TARGET}-part3 ONLINE 0 0 0"
        self.assertNotEqual(self.pool_check("restore", rows), 0)
        self.assertEqual(self.pool_check("verify", rows), 0)
        self.assertNotEqual(self.pool_check("verify", rows, "resilver in progress"), 0)
        self.assertEqual(self.pool_check("finish-boot", rows + "  (resilvering)", "resilver in progress"), 0)
        self.assertNotEqual(self.pool_check("finish-boot", rows.replace("ONLINE 0 0 0", "FAULTED 0 0 0")), 0)

    def test_extra_vdev_errors_and_wrong_survivor_are_refused(self) -> None:
        rows = f"rpool ONLINE 0 0 0\n{SOURCE} ONLINE 0 0 0"
        for bad in (
            rows + "\n/dev/sdz ONLINE 0 0 0",
            rows.replace("0 0 0", "1 0 0"),
            rows.replace(SOURCE, "/dev/disk/by-id/ata-WRONG-part3"),
            rows.replace("ONLINE", "DEGRADED"),
        ):
            with self.subTest(rows=bad):
                self.assertNotEqual(self.pool_check("restore", bad), 0)

    def run_job(self, mode: str, target: str, serial: str, confirmation: str = "") -> tuple:
        """Replace SSH with a local sink; never connect or execute the payload."""
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            ssh = tmp / "ssh"
            ssh.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$CAPTURE/args"\ncat > "$CAPTURE/payload"\n')
            ssh.chmod(0o700)
            env = dict(os.environ, PATH=f"{tmp}:{os.environ['PATH']}", CAPTURE=str(tmp),
                       MIRROR_SCRIPTS_DIR=str(SCRIPTS), MIRROR_MODE=mode,
                       REPLACEMENT_DISK=target, REPLACEMENT_SERIAL=serial,
                       CONFIRM_REPLACEMENT_SERIAL=confirmation)
            result = subprocess.run(["bash", str(SCRIPTS / "run-job.sh")], env=env,
                                    capture_output=True, text=True, check=False)
            args = (tmp / "args").read_text() if (tmp / "args").exists() else ""
            payload = (tmp / "payload").read_text() if (tmp / "payload").exists() else ""
            return result.returncode, args, payload

    def test_restore_requires_matching_confirmation(self) -> None:
        for mode in ("restore", "finish-boot"):
            for confirm in ("", "WRONG"):
                result, args, _ = self.run_job(mode, TARGET, "NEW123", confirm)
                self.assertNotEqual(result, 0)
                self.assertFalse(args)

    def test_shell_injection_and_partition_arguments_are_refused(self) -> None:
        for target, serial in ((TARGET + "';id", "NEW123"), (TARGET + "-part3", "NEW123"), (TARGET, "$(id)")):
            result, args, _ = self.run_job("plan", target, serial)
            self.assertNotEqual(result, 0)
            self.assertFalse(args)

    def test_valid_plan_streams_canonical_script_with_strict_host_key_checking(self) -> None:
        result, args, payload = self.run_job("plan", TARGET, "NEW123")
        self.assertEqual(result, 0)
        self.assertIn("StrictHostKeyChecking=yes", args)
        self.assertIn("root@still-fawn.maas", args)
        self.assertEqual(payload, (SCRIPTS / "restore-mirror.sh").read_text())

    def test_inspect_ignores_unused_identity_fields(self) -> None:
        result, args, _ = self.run_job("inspect", "';id", "$(id)")
        self.assertEqual(result, 0)
        self.assertIn("--remote 'inspect' '' ''", args)

    def test_kustomize_hash_and_job_safety(self) -> None:
        rendered = subprocess.check_output(["kubectl", "kustomize", str(DEPLOY)], text=True)
        docs = list(yaml.safe_load_all(rendered))
        job = next(d for d in docs if d["kind"] == "Job")
        cm = next(d for d in docs if d["kind"] == "ConfigMap")
        spec = job["spec"]
        self.assertIsInstance(spec["suspend"], bool)
        self.assertEqual(spec["backoffLimit"], 0)
        self.assertNotIn("ttlSecondsAfterFinished", spec)
        pod = spec["template"]["spec"]
        self.assertEqual(pod["restartPolicy"], "Never")
        self.assertFalse(pod["automountServiceAccountToken"])
        volume = next(v for v in pod["volumes"] if v["name"] == "scripts")
        self.assertEqual(volume["configMap"]["name"], cm["metadata"]["name"])
        self.assertNotEqual(cm["metadata"]["name"], "still-fawn-mirror-scripts")
        self.assertEqual(cm["data"]["restore-mirror.sh"], (SCRIPTS / "restore-mirror.sh").read_text())
        env = {e["name"]: e["value"] for e in pod["containers"][0]["env"]}
        self.assertIn(env["MIRROR_MODE"], ("inspect", "plan", "restore", "finish-boot", "verify"))
        if env["MIRROR_MODE"] in ("restore", "finish-boot"):
            self.assertTrue(env["REPLACEMENT_SERIAL"])
            self.assertEqual(env["CONFIRM_REPLACEMENT_SERIAL"], env["REPLACEMENT_SERIAL"])
            self.assertNotIn(env["REPLACEMENT_SERIAL"], ("TPBF2509220070101290", "TPBF2211070040100214"))
        else:
            self.assertEqual(env["CONFIRM_REPLACEMENT_SERIAL"], "")

    def test_script_change_updates_job_template(self) -> None:
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "deploy"
            shutil.copytree(DEPLOY, copy)
            def config_name() -> str:
                rendered = subprocess.check_output(["kubectl", "kustomize", str(copy)], text=True)
                job = next(d for d in yaml.safe_load_all(rendered) if d["kind"] == "Job")
                volumes = job["spec"]["template"]["spec"]["volumes"]
                return next(v["configMap"]["name"] for v in volumes if v["name"] == "scripts")
            original = config_name()
            with (copy / "scripts/restore-mirror.sh").open("a") as handle:
                handle.write("\n# Simulated reviewed script revision\n")
            self.assertNotEqual(config_name(), original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
