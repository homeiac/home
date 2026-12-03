"""A resource-declared Daft GPU operation on retained real image bytes."""
import json
import os
import socket

import daft


@daft.cls(gpus=1)
class GpuImageMetrics:
    """Let Daft/Ray place CUDA work on an allocated GPU worker."""

    def __init__(self) -> None:
        import cupy as cp
        self.cp = cp
        cp.cuda.Device(0).use()
        self.device = cp.cuda.runtime.getDeviceProperties(0)["name"].decode()

    @daft.method(return_dtype=daft.DataType.string())
    def measure(self, raw: bytes) -> str:
        """Execute a CUDA reduction and compare its exact result with the CPU."""
        import io
        import numpy as np
        from PIL import Image
        import ray

        pixels = np.asarray(Image.open(io.BytesIO(raw)).convert("RGB"), dtype=np.uint8)
        device_pixels = self.cp.asarray(pixels)
        actual = int(device_pixels.sum(dtype=self.cp.uint64).get())
        expected = int(pixels.sum(dtype=np.uint64))
        if actual != expected:
            raise ValueError("cuda_image_reduction_mismatch")
        return json.dumps({"device": self.device, "sum_rgb": actual,
                           "hostname": socket.gethostname(), "pid": os.getpid(),
                           "ray_node_id": ray.get_runtime_context().get_node_id(),
                           "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
                           "exact_cpu_match": True})
