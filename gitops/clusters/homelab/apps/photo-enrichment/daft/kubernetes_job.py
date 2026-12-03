"""Qualify the official Kubernetes chart using the retained, verified cohort.

This job has no native queue mutation or model calls. Credentials stay on the
driver; workers receive verified image bytes and saved body observations only.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import time
import argparse


PACKAGES = ["daft==0.7.26", "pyarrow==25.0.1", "numpy==2.3.5", "pillow==12.2.0"]
BASE = "/var/lib/household-video-daft"


def digest(raw: bytes) -> str:
    """Identify exact retained bytes."""
    return hashlib.sha256(raw).hexdigest()


def main() -> None:
    """Read existing evidence, execute Daft in pods, durably return its receipt."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu", action="store_true")
    args = parser.parse_args()
    import daft
    from daft.functions import decode_image
    import paramiko
    import pyarrow.parquet as pq
    import ray
    from enrich import image_metrics

    started = time.time()
    client = paramiko.SSHClient()
    client.load_host_keys("/hostkeys/known_hosts")
    client.connect("pumped-piglet.maas", username="root",
                   key_filename="/credentials/id_ed25519", allow_agent=False,
                   look_for_keys=False, timeout=20, banner_timeout=20, auth_timeout=20)
    with client, client.open_sftp() as sftp:
        def read(path: str) -> bytes:
            with sftp.open(path, "rb") as stream:
                return stream.read()

        verification = json.loads(read(BASE + "/verification.json"))
        reference = verification["comparisons"][0]
        if not reference["exact_measurement_and_body_reuse_match"]:
            raise ValueError("reference_not_verified")
        folder = BASE + "/runs/" + reference["run"]
        summary = json.loads(read(folder + "/summary.json"))
        inputs = read(folder + "/inputs.json")
        if digest(inputs) != summary["input_sha256"]:
            raise ValueError("reference_inputs_changed")
        prior_bytes = read(folder + "/enriched.parquet")
        if digest(prior_bytes) != summary["output_sha256"]:
            raise ValueError("reference_output_changed")
        prior = pq.read_table(io.BytesIO(prior_bytes)).to_pylist()
        rows = json.loads(inputs)
        for row in rows:
            frame = read(row["frame_path"])
            if digest(frame) != row["frame_sha256"]:
                raise ValueError("retained_frame_changed")
            row["image_bytes"] = frame

        # This Kubernetes Job is not itself a Ray node. Use the chart's Ray
        # Client endpoint; a native GCS connection needs a local raylet.
        ray.init(address=os.environ["RAY_ADDRESS"], runtime_env={
            "pip": PACKAGES + (["cupy-cuda12x==13.6.0"] if args.gpu else []), "working_dir": "/bundle",
            "env_vars": {key: value for key, value in os.environ.items()
                         if key.startswith("OTEL_") or key == "DO_NOT_TRACK"}})
        daft.set_runner_ray()
        df = daft.from_pylist(rows).into_partitions(len(rows))
        result = df.with_column("image_metrics", image_metrics(decode_image(df["image_bytes"])))
        if args.gpu:
            from gpu_metrics import GpuImageMetrics
            gpu = GpuImageMetrics()
            result = result.with_column("gpu_metrics", gpu.measure(result["image_bytes"]))
        result = result.exclude("image_bytes")
        output = result.to_arrow()
        actual = output.to_pylist()

        def normalized(items: list[dict]) -> dict:
            values = {}
            for row in items:
                metrics = json.loads(row["image_metrics"])
                for field in ("hostname", "pid", "ray_node_id"):
                    metrics.pop(field, None)
                key = (row["asset"], row["sample_id"], row["manifest_sha256"])
                if key in values:
                    raise ValueError("duplicate_frame_identity")
                values[key] = (metrics, row["frame_sha256"], row["body_observations_json"])
            return values

        if normalized(actual) != normalized(prior):
            raise ValueError("kubernetes_result_differs_from_verified_reference")
        metrics = [json.loads(row["image_metrics"]) for row in actual]
        gpu_metrics = [json.loads(row["gpu_metrics"]) for row in actual] if args.gpu else []
        receipt = {
            "driver_host": socket.gethostname(), "started": started,
            "finished": time.time(), "frames": len(actual),
            "input_sha256": digest(inputs), "daft": daft.__version__,
            "ray": ray.__version__, "existing_body_observations": sum(row["existing_body_count"] for row in actual),
            "executor_hosts": sorted({value["hostname"] for value in metrics}),
            "executor_nodes": sorted({value.get("ray_node_id", "") for value in metrics}),
            "gpu_devices": sorted({value["device"] for value in gpu_metrics}),
            "gpu_executor_hosts": sorted({value["hostname"] for value in gpu_metrics}),
            "gpu_frame_reductions": len(gpu_metrics),
            "mode": "gpu-qualification" if args.gpu else "cpu",
            "exact_measurement_and_body_reuse_match": True,
            "canonical_acceptance": False, "model_calls": 0,
            "code_sha256": {path.name: digest(path.read_bytes()) for path in Path("/bundle").glob("*.py")},
        }
        run = digest(json.dumps(receipt["code_sha256"], sort_keys=True).encode() + inputs)
        root = BASE + "/kubernetes"
        try:
            sftp.stat(root)
        except FileNotFoundError:
            sftp.mkdir(root, mode=0o700)
        # Content-addressed results retain retries without mutating canonical data.
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "result.parquet"
            pq.write_table(output, path)
            receipt["output_sha256"] = digest(path.read_bytes())
            target = root + "/" + run + "-" + receipt["output_sha256"]
            for suffix, data in ((".parquet", path.read_bytes()), (".json", json.dumps(receipt, sort_keys=True).encode())):
                temporary = target + suffix + ".partial"
                with sftp.open(temporary, "wb") as stream:
                    stream.write(data)
                sftp.posix_rename(temporary, target + suffix)
                if digest(read(target + suffix)) != digest(data):
                    raise ValueError("durable_output_verification_failed")
            receipt["stored_result"] = target + ".json"
        print(json.dumps(receipt), flush=True)
        ray.shutdown()


if __name__ == "__main__":
    main()
