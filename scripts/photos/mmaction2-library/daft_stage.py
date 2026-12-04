"""Daft GPU UDF with an isolated MMAction2 interpreter on the allocated Ray worker."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import time

import daft


@daft.cls(cpus=.5, gpus=.5)
class ActionPipeline:
    """Reserve a logical GPU share; physical VRAM is independently observed."""

    @daft.method(return_dtype=daft.DataType.string())
    def infer(self, packet_json: str) -> str:
        import ray
        packet = json.loads(packet_json)
        root = Path(packet['runtime'])
        if not root.is_relative_to('/tmp/household-mmaction2'):
            raise ValueError('runtime_scope')
        if not os.environ.get('CUDA_VISIBLE_DEVICES'):
            raise ValueError('ray_gpu_allocation_required')
        bundle = Path(packet['bundle'])
        if hashlib.sha256((bundle/'input.json').read_bytes()).hexdigest() != packet['input_sha256']:
            raise ValueError('input_packet_digest')
        code = Path(packet['code'])
        for name, sha in packet['code_sha256'].items():
            if hashlib.sha256((code/name).read_bytes()).hexdigest() != sha:
                raise ValueError('worker_code_changed')
        output = bundle/'output.json'
        started = time.time()
        with (bundle/'inference.log').open('a') as log:
            result = subprocess.run([str(root/'venv/bin/python'), str(code/'run_pipeline.py'),
                '--bundle', str(bundle), '--artifacts', str(root/'artifacts'), '--output', str(output)],
                stdout=log, stderr=subprocess.STDOUT, env={**os.environ,
                'YOLO_CONFIG_DIR': str(root/'yolo-settings'), 'YOLO_AUTOINSTALL': 'False',
                'ACTION_CUDA_MEMORY_FRACTION': '.25', 'ACTION_PROGRESS_FILE': str(bundle/'progress.json')})
        if result.returncode:
            raise RuntimeError('action_pipeline_failed; inspect retained inference.log')
        value = json.loads(output.read_bytes())
        value['daft_execution'] = {'daft': daft.__version__, 'ray': ray.__version__,
            'ray_node_id': ray.get_runtime_context().get_node_id(), 'worker': socket.gethostname(),
            'assigned_resources': ray.get_runtime_context().get_assigned_resources(),
            'cuda_visible_devices': os.environ['CUDA_VISIBLE_DEVICES'], 'started': started,
            'queue_wait_seconds': started-packet['submitted'], 'finished': time.time()}
        return json.dumps(value, allow_nan=False)


if __name__ == '__main__':
    import sys
    import ray
    packet = json.loads(Path(sys.argv[1]).read_bytes())
    ray.init(address='auto', runtime_env={'working_dir': str(Path(__file__).parent),
        'env_vars': {k: v for k, v in os.environ.items() if k.startswith('OTEL_') or k == 'DO_NOT_TRACK'}})
    daft.set_runner_ray()
    frame = daft.from_pylist([{'packet': json.dumps(packet)}])
    worker = ActionPipeline()
    result = frame.select(worker.infer(frame['packet']).alias('result')).to_arrow().to_pylist()[0]['result']
    Path(sys.argv[2]).write_text(result)
    print(json.dumps({'kind': 'daft_completed', 'path': sys.argv[2],
                      'sha256': hashlib.sha256(result.encode()).hexdigest()}), flush=True)
    ray.shutdown()
