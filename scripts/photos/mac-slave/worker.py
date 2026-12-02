"""Optional Mac executor: no queue, source selection, index or acceptance authority."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import time
import tempfile


DIRECT_SOURCE = r'''
import json,os,pathlib,stat,subprocess,sys
packet=json.loads(sys.stdin.buffer.readline());logical=pathlib.PurePosixPath(json.loads(packet['source_version'])[0]);relative=logical.relative_to('/external/gphotos')
if not relative.parts or '..' in relative.parts:raise ValueError('source_path_scope')
pid=int(subprocess.check_output(['systemctl','show','photo-enrichment-gui.service','--property=MainPID','--value']))
argv=pathlib.Path('/proc',str(pid),'cmdline').read_bytes().split(b'\0');roots=[]
for i,v in enumerate(argv):
 if v==b'--library' and i+1<len(argv):roots.append(os.fsdecode(argv[i+1]))
 elif v.startswith(b'--library='):roots.append(os.fsdecode(v.split(b'=',1)[1]))
if len(roots)!=1:raise ValueError('source_library_binding')
root=pathlib.Path(roots[0]).resolve(strict=True);path=(root/relative).resolve(strict=True);path.relative_to(root)
fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
stamp=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
with os.fdopen(fd,'rb',buffering=0) as stream:
 before=os.fstat(fd);pathlib.Path('/proc/self/fd',str(fd)).resolve(strict=True).relative_to(root)
 if not stat.S_ISREG(before.st_mode) or before.st_size!=packet['source_bytes'] or stamp(path.stat())!=stamp(before):raise ValueError('source_identity')
 offset=0
 for line in sys.stdin.buffer:
  request=json.loads(line);n=request['bytes']
  if request['offset']!=offset or type(n) is not int or not 0<n<=8*1024*1024 or offset+n>before.st_size:raise ValueError('source_range')
  if stamp(os.fstat(fd))!=stamp(before) or stamp(path.stat())!=stamp(before):raise ValueError('source_changed')
  data=stream.read(n)
  if len(data)!=n:raise ValueError('source_truncated')
  sys.stdout.buffer.write(data);sys.stdout.buffer.flush();offset+=n
 if offset!=before.st_size or stamp(os.fstat(fd))!=stamp(before) or stamp(path.stat())!=stamp(before):raise ValueError('source_incomplete_or_changed')
'''


def direct_copy(worker, task, output):
    """Piglet sends media directly; the persistent owner channel only authorizes."""
    plan=task['plan'];processes=[]
    with tempfile.TemporaryFile() as errors:
        try:
            access=subprocess.Popen(worker.command('--source-access',task['enrollment_id']),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors)
            processes.append(access)
            source=subprocess.Popen(worker.cfg['source_ssh']+[shlex.join(['/usr/bin/python3','-c',DIRECT_SOURCE])],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors)
            processes.append(source)
            source.stdin.write(encoded({'source_version':plan['source_version'],'source_bytes':plan['source_bytes']})+b'\n');source.stdin.flush()
            def authorize():
                access.stdin.write(encoded({'plan_sha256':task['plan_sha256']})+b'\n');access.stdin.flush()
                answer=json.loads(access.stdout.readline())
                expected={'authorized':True,'enrollment_id':task['enrollment_id'],'plan_sha256':task['plan_sha256'],'source_sha256':plan['source_sha256'],'source_bytes':plan['source_bytes']}
                if answer!=expected:raise ValueError('direct_source_authority')
            offset=0
            while offset<plan['source_bytes']:
                authorize();size=min(8*1024*1024,plan['source_bytes']-offset)
                source.stdin.write(encoded({'offset':offset,'bytes':size})+b'\n');source.stdin.flush()
                block=source.stdout.read(size)
                if len(block)!=size:raise ValueError('direct_source_truncated')
                output.write(block);offset+=size
            source.stdin.close()
            if source.wait()!=0:raise ValueError('direct_source_changed')
            authorize();access.stdin.close()
            if access.wait()!=0:raise ValueError('source_authority_cleanup')
        finally:
            for child in processes:
                if child.stdin and not child.stdin.closed:child.stdin.close()
                # EOF lets the native owner close its metadata children itself.
                child.wait()


def encoded(value):
    return json.dumps(value, sort_keys=True, allow_nan=False).encode()


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temp = path.with_suffix('.tmp')
    with temp.open('wb') as stream:
        stream.write(encoded(value)); stream.flush(); os.fsync(stream.fileno())
    temp.replace(path)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def authorized(task, now):
    authority = task['authority']
    if (authority['request_sha256'] != task['request_sha256']
            or authority.get('authorized') is not True
            or now < authority['observed']
            or now >= authority['deadline']):
        raise InterruptedError('server_authority_not_fresh')


def group_absent(pid):
    if type(pid) is not int or pid <= 0:
        raise ValueError('positive_process_identity_required')
    result = subprocess.run(['/bin/ps', '-axo', 'pid=,pgid='], capture_output=True, text=True, timeout=5, check=True)
    if not result.stdout.strip() or result.stderr.strip():
        raise RuntimeError('process_inventory_unavailable')
    return all(int(line.split()[1]) != pid for line in result.stdout.splitlines())


def execute(cfg, folder):
    sys.path[:0] = cfg['module_paths']
    from cricket.independent_chunks import run_request
    task = read(folder / 'task.json')
    # A model must not start until its PID and request are durably recorded.
    until = time.monotonic() + 30
    while not (folder / 'GO.json').exists():
        if time.monotonic() >= until:
            raise InterruptedError('launch_not_committed')
        time.sleep(.05)
    if read(folder / 'GO.json') != {'request_sha256': task['request_sha256']}:
        raise ValueError('launch_gate_binding')
    request = task['request']
    parameters = {k: Path(v) for k, v in cfg['parameters'].items()}
    def check():
        authorized(read(folder / 'task.json'), time.time())
    check()
    result = run_request(folder / 'request.json', task['request_sha256'],
                         request['cache']['path'], folder / 'output', Path(cfg['session']),
                         parameters, authority=check,
                         renewal_path=folder / 'renewal.json',
                         progress=lambda phase, **fields: save(folder / 'progress.json',
                             {'observed': time.time(), 'phase': phase, **fields}))
    save(folder / 'returned.json', result)


class Worker:
    def __init__(self, cfg):
        self.cfg = cfg; self.root = Path(cfg['root']); self.children = {}; self.stopped = False
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = (self.root / 'worker.lock').open('a')
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.jobs = self.root / 'jobs'; self.jobs.mkdir(exist_ok=True)
        self.cache = Path(cfg['cache']); self.cache.mkdir(parents=True, exist_ok=True)
        self.ssh = cfg['ssh']
        self.io = ThreadPoolExecutor(max_workers=2)
        self.uploads = {}; self.fetching = None

    def command(self, *args):
        environment=['/usr/bin/env',*[key+'='+value for key,value in self.cfg['server_environment'].items()]]
        return self.ssh + [shlex.join([*environment,self.cfg['server_python'], self.cfg['server_script'],
                                      '--root', self.cfg['server_root'], *args])]

    def fetch(self, task):
        path = Path(task['path'])
        if path != self.cache / task['plan']['source_sha256']:
            raise ValueError('source_cache_path')
        if not path.exists():
            temp = path.with_suffix('.partial')
            with temp.open('wb') as stream:
                if self.cfg.get('source_ssh'):
                    direct_copy(self,task,stream)
                else:
                    subprocess.run(self.command('--fetch', task['enrollment_id']), stdout=stream,
                                   check=True)
            if temp.stat().st_size != task['plan']['source_bytes'] or digest(temp) != task['plan']['source_sha256']:
                raise ValueError('source_content_changed')
            temp.replace(path)
        elif path.stat().st_size != task['plan']['source_bytes'] or digest(path) != task['plan']['source_sha256']:
            raise ValueError('retained_source_content_changed')
        return {'enrollment_id': task['enrollment_id'], 'task_sha256': hashlib.sha256(encoded(task)).hexdigest(),
                'source_sha256': task['plan']['source_sha256'], 'source_bytes': path.stat().st_size,
                'path': str(path)}

    def finish(self, folder):
        state = read(folder / 'process.json'); pid = state['pid']
        if type(pid) is not int or pid <= 0:
            return None  # A lost launch acknowledgement is unknown ownership.
        child = self.children.get(folder.name)
        if child is not None and child.poll() is None:
            return None
        if not group_absent(pid):
            return None
        returned = folder / 'returned.json'
        if not returned.exists():
            task = read(folder / 'task.json')
            result = {'operation_id': folder.name, 'request_sha256': task['request_sha256'],
                      'verified_no_return': True, 'exit': child.returncode if child else None,
                      'cleanup': {'request_sha256': task['request_sha256'], 'all_reaped': True,
                      'remaining_pids': [], 'pid': pid, 'started': state['started'], 'observed': time.time()}}
            save(folder / 'failed.json', result)
            return result  # Native owner reconciles this exact failed attempt.
        task = read(folder / 'task.json')
        result = {'operation_id': folder.name, 'request_sha256': task['request_sha256'],
                  'cleanup': {'request_sha256': task['request_sha256'], 'return_sha256': digest(returned),
                  'all_reaped': True, 'remaining_pids': [], 'pid': pid,
                  'started': state['started'], 'observed': time.time()}}
        destination = task['server_output']
        if destination != self.cfg['server_root'] + '/mail/' + folder.name:
            raise ValueError('server_output_scope')
        # Only this exact task's native output; the server rehashes the inventory.
        shell = shlex.join(self.ssh[:-1])
        target = self.ssh[-1] + ':' + shlex.quote(destination + '/')
        subprocess.run(['rsync', '-a', '--safe-links', '-e', shell,
                        str(folder / 'output'), str(returned), target], check=True)
        save(folder / 'completed.json', result)
        return result

    def run(self):
        caches = []
        while not self.stopped:
            try:
                completed = []; running = []
                for folder in sorted(self.jobs.iterdir()):
                    if not folder.is_dir() or not (folder / 'process.json').exists():
                        continue
                    if (folder / 'completed.json').exists():
                        completed.append(read(folder / 'completed.json'))
                    elif (folder / 'failed.json').exists():
                        completed.append(read(folder / 'failed.json'))
                    elif not (folder / 'failed.json').exists():
                        future = self.uploads.get(folder.name)
                        if future is None:
                            child = self.children.get(folder.name)
                            if child is not None and child.poll() is None:
                                running.append(folder.name)
                                continue
                            self.uploads[folder.name] = self.io.submit(self.finish, folder)
                            running.append(folder.name)
                        elif future.done():
                            del self.uploads[folder.name]
                            result = future.result()
                            if result: completed.append(result)
                            else: running.append(folder.name)
                        else: running.append(folder.name)
                if self.fetching is not None and self.fetching.done():
                    future = self.fetching; self.fetching = None
                    caches.append(future.result())
                packet = {'worker': self.cfg['worker'], 'observed': time.time(), 'running': running,
                          'completions': completed, 'caches': caches}
                response = subprocess.run(self.command('--poll'), input=encoded(packet),
                              capture_output=True, timeout=20, check=True)
                tasks = json.loads(response.stdout)['tasks']; caches = []
                # Refresh every running task before doing potentially slow I/O.
                for task in tasks:
                    if task['kind'] != 'chunk': continue
                    folder = self.jobs / task['operation_id']
                    folder.mkdir(mode=0o700, exist_ok=True)
                    previous = folder / 'task.json'
                    if previous.exists() and read(previous)['request_sha256'] != task['request_sha256']:
                        raise ValueError('immutable_task_changed')
                    save(previous, task)
                    authority = task['authority']
                    if authority.get('authorized') is True:
                        renewal = {k: authority[k] for k in ('request_sha256', 'chunk_id', 'attempt', 'generation', 'deadline')}
                        save(folder / 'renewal.json', renewal)
                for task in tasks:
                    if task['kind'] != 'chunk': continue
                    folder = self.jobs / task['operation_id']
                    if (folder / 'process.json').exists(): continue
                    if len(running) >= self.cfg['slots']: break
                    authorized(task, time.time())
                    save(folder / 'request.json', task['request'])
                    env = {**os.environ, 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1',
                           'MKL_NUM_THREADS': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
                    with (folder / 'stdout').open('ab') as out, (folder / 'stderr').open('ab') as err:
                        save(folder / 'process.json', {'pid': None, 'started': time.time(),
                             'request_sha256': task['request_sha256'], 'state': 'launching'})
                        child = subprocess.Popen([sys.executable, __file__, '--config', self.cfg['config'],
                            '--execute', str(folder)], stdout=out, stderr=err, env=env, start_new_session=True)
                    self.children[folder.name] = child
                    save(folder / 'process.json', {'pid': child.pid, 'started': time.time(),
                         'request_sha256': task['request_sha256']})
                    save(folder / 'GO.json', {'request_sha256': task['request_sha256']})
                    running.append(folder.name)
                # Transfers cannot block fresh execution-authority delivery.
                if self.fetching is None:
                    for task in tasks:
                        if task['kind'] == 'cache':
                            self.fetching = self.io.submit(self.fetch, task); break
                save(self.root / 'progress.json', {'observed': time.time(), 'running': running,
                     'completed': len(completed), 'slots': self.cfg['slots']})
            except Exception as exc:
                save(self.root / 'error.json', {'observed': time.time(), 'error': type(exc).__name__ + ':' + str(exc)})
            time.sleep(2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--execute', type=Path)
    args = parser.parse_args(); cfg = read(args.config); cfg['config'] = str(args.config)
    if args.execute:
        execute(cfg, args.execute)
    else:
        worker = Worker(cfg)
        def stop(*_): worker.stopped = True
        signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)
        worker.run()


if __name__ == '__main__':
    main()
