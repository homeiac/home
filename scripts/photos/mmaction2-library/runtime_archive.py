"""Persist a qualified independent runtime and restore it after a worker replacement."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

K = ['/var/lib/household-video/kubectl', '--kubeconfig', '/var/lib/household-video/kubeconfig',
     '--request-timeout=20s', '-n', 'claudecodeui']


def ready_worker() -> dict:
    pods = json.loads(subprocess.check_output(K+['get', 'pods', '-o', 'json']))['items']
    ready = [p for p in pods if p['metadata']['name'].startswith('household-video-daft-gpu-worker-')
             and any(c['type'] == 'Ready' and c['status'] == 'True' for c in p['status'].get('conditions', []))]
    if len(ready) != 1:
        raise ValueError('one_ready_gpu_worker_required')
    return ready[0]


def freeze(root: Path, original: Path) -> None:
    """Copy dependencies into our own runtime; do not alter the comparison venv."""
    ready = json.loads((original/'result.json').read_bytes())
    identity = ready['identity']; pod = ready_worker()
    if pod['metadata']['uid'] != identity['uid']:
        raise ValueError('qualified_worker_changed_before_archive')
    target = identity['root']+'-standalone'
    code = r'''import pathlib,shutil,sys,json
old=pathlib.Path(sys.argv[1]);new=pathlib.Path(sys.argv[2])
if not new.exists():shutil.copytree(old,new,ignore=shutil.ignore_patterns('runs'),symlinks=True)
site=next((new/'venv/lib').glob('python*/site-packages'))
base=pathlib.Path((site/'qualified-action-base.pth').read_text().strip())
if not (new/'base-site').exists():shutil.copytree(base,new/'base-site',symlinks=True)
(site/'qualified-action-base.pth').write_text(str(new/'base-site')+'\n')
source=next((new/'upstream').glob('mmaction2-*'))
(site/'mmaction-upstream.pth').write_text('import sys; sys.path.insert(0, '+repr(str(source))+')\n')
'''
    command = K+['exec', '-i', identity['pod'], '-c', 'ray-worker', '--']
    subprocess.run(command+['python', '-c', code, identity['root'], target], check=True)
    subprocess.run(command+[target+'/venv/bin/python', '-c',
        'import torch,mmcv,ultralytics; from mmaction.apis import init_recognizer; print(torch.__version__)'], check=True)
    root.mkdir(parents=True, exist_ok=True)
    partial = root/'runtime.tar.partial'
    with partial.open('wb') as output:
        subprocess.run(command+['tar', '-C', target, '-cf', '-', '.'], stdout=output, check=True)
        output.flush(); os.fsync(output.fileno())
    partial.replace(root/'runtime.tar')
    with (root/'runtime.tar').open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    image = next(c['image'] for c in pod['spec']['containers'] if c['name'] == 'ray-worker')
    value = {'exit': 0, 'archive_sha256': sha, 'image': image, 'finished': time.time(),
             'identity': {**identity, 'root': target}, 'independent_dependencies': True}
    from publish_result import durable
    durable(root/'archive.json', value)
    durable(root/'result.json', value)


def ensure(root: Path) -> dict:
    """Restore pinned bytes only onto the identical qualified container image."""
    value = json.loads((root/'archive.json').read_bytes())
    pod = ready_worker(); identity = value['identity']
    image = next(c['image'] for c in pod['spec']['containers'] if c['name'] == 'ray-worker')
    if image != value['image']:
        raise ValueError('runtime_image_changed_requires_qualification')
    identity = {**identity, 'pod': pod['metadata']['name'], 'uid': pod['metadata']['uid'], 'node': pod['spec']['nodeName']}
    command = K+['exec', '-i', identity['pod'], '-c', 'ray-worker', '--']
    check = subprocess.run(command+['test', '-f', identity['root']+'/.archive-'+value['archive_sha256']])
    if check.returncode:
        with (root/'runtime.tar').open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != value['archive_sha256']:
                raise ValueError('runtime_archive_changed')
        subprocess.run(command+['mkdir', '-p', identity['root']], check=True)
        with (root/'runtime.tar').open('rb') as stream:
            subprocess.run(command+['tar', '-C', identity['root'], '-xf', '-'], stdin=stream, check=True)
        subprocess.run(command+[identity['root']+'/venv/bin/python', '-c',
            'import torch,mmcv; from mmaction.apis import init_recognizer; assert torch.cuda.is_available()'], check=True)
        subprocess.run(command+['touch', identity['root']+'/.archive-'+value['archive_sha256']], check=True)
    value.update(identity=identity, observed=time.time())
    temporary = root/'result.partial'
    with temporary.open('w') as out:
        json.dump(value, out); out.flush(); os.fsync(out.fileno())
    temporary.replace(root/'result.json')
    return value


if __name__ == '__main__':
    import sys
    freeze(Path(sys.argv[1]), Path(sys.argv[2]))
