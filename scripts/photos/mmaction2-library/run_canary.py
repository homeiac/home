"""Piglet-owned source-to-Daft canary; original queues and jobs remain read-only."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from source_inputs import native_snapshot, prepare_source


def main(root: Path) -> None:
    packet = json.loads((root/'packet.json').read_bytes())
    code = root/'code'
    ready = json.loads((Path(packet['runtime_root'])/'result.json').read_bytes())
    if ready['exit'] != 0:
        raise ValueError('runtime_unqualified')
    identity = ready['identity']
    k = ['/var/lib/household-video/kubectl', '--kubeconfig', '/var/lib/household-video/kubeconfig',
         '--request-timeout=20s', '-n', 'claudecodeui']
    pod = json.loads(subprocess.check_output(k+['get', 'pod', identity['pod'], '-o', 'json']))
    if pod['metadata']['uid'] != identity['uid']:
        raise ValueError('worker_changed')
    def execute(argv: list[str], **kwargs):
        return subprocess.run(k+['exec', '-i', identity['pod'], '-c', 'ray-worker', '--']+argv,
                              check=True, **kwargs)
    jobs, stages = native_snapshot()
    job = next(j for j in jobs if j['asset'] == packet['asset'])
    selected = prepare_source(job, stages[job['asset'], job['source_version']], root/'inputs', packet['profile'])
    (root/'input-receipt.json').write_text(json.dumps(selected, sort_keys=True))
    target = identity['root']+'/runs/'+root.name
    execute(['mkdir', '-p', target+'/code', target+'/bundle'])
    for source, destination in ((code, target+'/code'), (Path(selected['directory']), target+'/bundle')):
        transfer = subprocess.Popen(['tar', '-C', str(source), '-cf', '-', '.'], stdout=subprocess.PIPE)
        try:
            execute(['tar', '-xf', '-', '-C', destination], stdin=transfer.stdout)
        finally:
            transfer.stdout.close()
        if transfer.wait() != 0:
            raise ValueError('worker_transfer')
    work = {'runtime': identity['root'], 'bundle': target+'/bundle', 'code': target+'/code',
            'input_sha256': selected['input_sha256'], 'submitted': time.time(),
            'code_sha256': {name: hashlib.sha256((code/name).read_bytes()).hexdigest()
                            for name in ('run_pipeline.py', 'contracts.py', 'daft_stage.py')}}
    execute(['python', '-c', 'import pathlib,sys;pathlib.Path(sys.argv[1]).write_text(sys.stdin.read())',
             target+'/packet.json'], input=json.dumps(work), text=True)
    (root/'execution.json').write_text(json.dumps({'identity': identity, 'work': work, 'image':
        next(c['image'] for c in pod['spec']['containers'] if c['name'] == 'ray-worker'),
        'selected': selected, 'native_counts': {state: sum(j['state'] == state for j in jobs) for state in {j['state'] for j in jobs}}}))
    stopped = threading.Event()
    def observe():
        while not stopped.is_set():
            result = subprocess.run(k+['exec', identity['pod'], '-c', 'ray-worker', '--', 'nvidia-smi',
                '--query-gpu=memory.total,memory.used,utilization.gpu,utilization.decoder', '--format=csv,noheader,nounits'],
                capture_output=True, text=True, timeout=25)
            with (root/'gpu.jsonl').open('a') as log:
                log.write(json.dumps({'observed': time.time(), 'exit': result.returncode,
                                      'gpu': result.stdout.strip()})+'\n')
            stage = subprocess.run(k+['exec', identity['pod'], '-c', 'ray-worker', '--', 'cat', target+'/bundle/progress.json'], capture_output=True, text=True, timeout=25)
            progress = json.loads(stage.stdout) if stage.returncode == 0 else {'stage': 'queue_or_startup', 'observed': time.time()}
            progress.update(asset=job['asset'], worker=identity['pod'], backend='cuda', monitor_observed=time.time())
            destination = root/'progress.json'
            destination.with_suffix('.partial').write_text(json.dumps(progress))
            destination.with_suffix('.partial').replace(destination)
            stopped.wait(5)
    monitor = threading.Thread(target=observe, daemon=True)
    monitor.start()
    try:
        with (root/'driver.log').open('a') as log:
            result = subprocess.run(k+['exec', identity['pod'], '-c', 'ray-worker', '--', 'python',
                target+'/code/daft_stage.py', target+'/packet.json', target+'/result.json'],
                stdout=log, stderr=subprocess.STDOUT)
        for remote_name, local_name in ((target+'/bundle/inference.log', 'inference.log'),
                                        (target+'/result.json', 'model-result.json')):
            with (root/local_name).open('wb') as out:
                subprocess.run(k+['exec', identity['pod'], '-c', 'ray-worker', '--', 'cat', remote_name],
                               stdout=out, stderr=subprocess.DEVNULL)
        receipt = {'exit': result.returncode, 'finished': time.time(), 'identity': identity,
                   'selected': selected, 'mac_required': False}
        if result.returncode == 0:
            output = json.loads((root/'model-result.json').read_bytes())
            receipt.update(frames=output['reuse']['frames'], faces=len(output['faces']),
                           observations=len(output['observations']), windows=len(output['windows']),
                           model_result_sha256=hashlib.sha256((root/'model-result.json').read_bytes()).hexdigest(),
                           query_visible=False)
        (root/'result.json').write_text(json.dumps(receipt, sort_keys=True))
        print(json.dumps(receipt), flush=True)
    finally:
        stopped.set(); monitor.join(timeout=30)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    try:
        main(root)
    except Exception as error:
        (root/'error.json').write_text(json.dumps({'observed': time.time(), 'error': type(error).__name__, 'detail': str(error)[:1000]}))
        raise
