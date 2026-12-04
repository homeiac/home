"""Repair only archive members that differ, using retained pinned runtime bytes."""
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
import threading

from runtime_archive import K, ready_worker


def repair(root: Path) -> dict:
    value = json.loads((root/'archive.json').read_bytes()); target = value['identity']['root']
    pod = ready_worker()
    if next(c['image'] for c in pod['spec']['containers'] if c['name'] == 'ray-worker') != value['image']:
        raise ValueError('runtime_image_changed')
    with (root/'runtime.tar').open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != value['archive_sha256']:
            raise ValueError('archive_digest')
    manifest = {}
    with tarfile.open(root/'runtime.tar') as archive:
        for member in archive:
            if member.isfile():
                manifest[member.name] = {'sha256': hashlib.file_digest(archive.extractfile(member), 'sha256').hexdigest()}
            elif member.issym():
                manifest[member.name] = {'link': member.linkname}
    command = K+['exec', '-i', pod['metadata']['name'], '-c', 'ray-worker', '--']
    subprocess.run(command+['mkdir', '-p', target], check=True, timeout=20)
    verify = '''import hashlib,json,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path(p['root']);bad=[]
for name,expected in p['files'].items():
 f=root/name
 try:
  if 'link' in expected:valid=f.is_symlink() and str(f.readlink())==expected['link']
  else:
   with f.open('rb') as stream:valid=hashlib.file_digest(stream,'sha256').hexdigest()==expected['sha256']
 except OSError:valid=False
 if not valid:bad.append(name)
print(json.dumps(bad))'''
    def mismatch():
        result = subprocess.run(command+['python', '-c', verify], input=json.dumps({'root': target, 'files': manifest}),
                                text=True, capture_output=True, check=True, timeout=180)
        return json.loads(result.stdout)
    bad = mismatch()
    if bad:
        patch = root/'repair.tar.gz'
        with tarfile.open(root/'runtime.tar') as source, tarfile.open(patch, 'w:gz', compresslevel=1) as out:
            for name in bad:
                member = source.getmember(name)
                out.addfile(member, source.extractfile(member) if member.isfile() else None)
        with patch.open('rb') as stream:
            subprocess.run(command+['tar', '-xzf', '-', '-C', target], stdin=stream, check=True, timeout=180)
    remaining = mismatch()
    if remaining:
        raise ValueError('runtime_repair_incomplete')
    subprocess.run(command+[target+'/venv/bin/python', '-c',
        'import torch,mmcv; from mmaction.apis import init_recognizer; assert torch.cuda.is_available(); print(torch.__version__)'], check=True, timeout=60)
    subprocess.run(command+['touch', target+'/.archive-'+value['archive_sha256']], check=True, timeout=20)
    result = {'archive_sha256': value['archive_sha256'], 'verified_members': len(manifest), 'repaired_members': bad,
              'pod': pod['metadata']['name'], 'uid': pod['metadata']['uid'], 'observed': __import__('time').time()}
    from publish_result import durable
    durable(root/('repair-'+str(__import__('time').time_ns())+'.json'), result)
    return result


if __name__ == '__main__':
    import sys
    print(json.dumps(repair(Path(sys.argv[1]))), flush=True)
