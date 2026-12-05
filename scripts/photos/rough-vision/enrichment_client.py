"""Install/query the finite relational adapter; keep a single authenticated session.

No model work, queue edits or service restarts. Installation uses the inventoried
Piglet route; credentials remain in its protected libpq configuration.
"""
import argparse
from contextlib import AbstractContextManager
import hashlib
import json
import os
from pathlib import Path
import select
import shlex
import subprocess
import sys
import threading
import time
from uuid import uuid4
from enrichment_repository import encoded, digest
from rollout_io import seal
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote, ssh

SESSIONS = {}
SESSION_LOCK = threading.Lock()


def session(config: dict, release: dict):
    """One connection per local Daft worker process; never serialize a live socket."""
    key = (config['server_python'], release['root'])
    with SESSION_LOCK:
        if key not in SESSIONS or not SESSIONS[key].usable:
            SESSIONS[key] = Client(config, release)
        return SESSIONS[key]


def close_sessions() -> None:
    with SESSION_LOCK:
        for client in SESSIONS.values():
            client.__exit__(None,None,None)
        SESSIONS.clear()

FILES = ('enrichment_repository.py', 'enrichment_server.py', 'enrichment_keys.sql', 'test_enrichment_keys_pg.py',
         'enrichment_tracing.py', 'rollout_telemetry.py', 'enrichment_keys_002.sql', 'enrichment_client.py')
INSTALL = r'''
import hashlib,json,os,pathlib,sys
p=json.load(sys.stdin)
raw=json.dumps(p['files'],sort_keys=True,separators=(',',':')).encode()
if hashlib.sha256(raw).hexdigest()!=p['digest']:raise ValueError('release_digest')
root=pathlib.Path('/var/lib/household-video/coordinator-v1/enrichment-keys/releases')/p['digest']
root.mkdir(parents=True,exist_ok=True)
for name,content in p['files'].items():
 if pathlib.Path(name).name!=name:raise ValueError('file_name')
 path=root/name;data=content.encode()
 if path.exists():
  if path.read_bytes()!=data:raise ValueError('immutable_release_changed')
 else:
  with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
fd=os.open(root,os.O_RDONLY);os.fsync(fd);os.close(fd)
print(json.dumps({'root':str(root),'digest':p['digest'],'files':{n:hashlib.sha256(v.encode()).hexdigest() for n,v in p['files'].items()}}))
'''


class Client(AbstractContextManager):
    def __init__(self, config: dict, release: dict):
        self.lock = threading.Lock()
        self.usable = True
        self.response_timeout = 45
        entrypoint = release.get('entrypoint','enrichment_server.py')
        if entrypoint not in ('enrichment_server.py','general_scale_server.py'):
            raise ValueError('unregistered_server_entrypoint')
        command = [config['server_python'], release['root'] + '/' + entrypoint]
        if entrypoint == 'general_scale_server.py':
            command += ['--config',release['root']+'/general-config.json']
        self.command = ssh('pumped-piglet') + [shlex.join(command)]
        self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, bufsize=1)
        try:
            self.ready = self._read()
        except Exception:
            self.invalidate()
            raise
        if not self.ready.get('ready'):
            raise RuntimeError('server_not_ready')

    def _read(self) -> dict:
        deadline = time.monotonic() + self.response_timeout
        pending = getattr(self, '_pending', b'')
        while b'\n' not in pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([self.process.stdout], [], [], remaining)[0]:
                raise TimeoutError('server_response_unknown_retry_same_operation')
            part = os.read(self.process.stdout.fileno(), 65536)
            if not part:
                raise RuntimeError('server_connection_closed_outcome_unknown')
            pending += part
        line, self._pending = pending.split(b'\n', 1)
        return json.loads(line)

    def call(self, op: str, **request) -> dict:
        with self.lock:
            if not self.usable:
                raise RuntimeError('session_invalid_new_session_same_operation_required')
            begin = time.perf_counter()
            request_id = uuid4().hex
            try:
                self.process.stdin.write(json.dumps({'op': op, **request, 'request_id': request_id}) + '\n')
                self.process.stdin.flush()
                response = self._read()
                if response.get('request_id') != request_id:
                    raise RuntimeError('response_correlation_mismatch')
            except Exception:
                self.invalidate()
                raise
        response['client_seconds'] = time.perf_counter() - begin
        if not response['ok']:
            raise RuntimeError(json.dumps(response))
        return response

    def __exit__(self, *args):
        self.usable = False
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            # Only our transport process; never signal shared server workers.
            self.process.terminate()
            self.process.wait(timeout=5)
        self.process.stdout.close()
        self.process.stderr.close()
        return False

    def invalidate(self) -> None:
        """A late response must never satisfy a different request."""
        self.usable = False
        if self.process.poll() is None:
            self.process.terminate()
        self.process.wait(timeout=5)
        self.process.stdin.close()
        self.process.stdout.close()
        self.process.stderr.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--release', type=Path)
    parser.add_argument('--install', action='store_true')
    parser.add_argument('--migrate', action='store_true')
    parser.add_argument('--harden-specialist-owner', action='store_true')
    parser.add_argument('--test-postgres', action='store_true')
    parser.add_argument('--outcome', type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_bytes())
    seal(args.output / 'client.py', Path(__file__).read_bytes())
    if args.install:
        files = {name: Path(__file__).with_name(name).read_text() for name in FILES}
        release = remote('pumped-piglet', INSTALL, {'files': files, 'digest': digest(files)})
        seal(args.output / 'release.json', encoded(release))
    else:
        release = json.loads(args.release.read_bytes())
    for flag, script in [(args.test_postgres, 'test_enrichment_keys_pg.py'), (args.migrate or args.harden_specialist_owner, 'enrichment_server.py')]:
        if flag:
            command = [config['server_python'], release['root'] + '/' + script]
            if script == 'enrichment_server.py':
                command += ['--migrate' if args.migrate else '--harden-specialist-owner']
            result = subprocess.run(ssh('pumped-piglet') + [shlex.join(command)], text=True, capture_output=True, timeout=120)
            seal(args.output / (script + '.execution.json'), encoded({'returncode': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr}))
            if result.returncode:
                raise RuntimeError('server_operation_failed_see_private_execution_receipt')
    if args.outcome:
        original = json.loads(args.outcome.read_bytes())
        outcomes = []
        with Client(config, release) as client:
            seal(args.output / 'session.json', encoded(client.ready))
            for item in original['items']:
                request = {'video_id': item['asset'], 'generic_run': item['publication']['generic_run'],
                           'stage_run': item['publication']['run']}
                request['operation_id'] = 'linked-enrichment-' + digest(request)
                publication = client.call('save_saved', **request)
                # Explicit thin-slice verification, never part of normal publish.
                query = client.call('read', operation_id=request['operation_id'])
                value = {'request': request, 'publish': publication, 'query': query}
                seal(args.output / (item['asset'] + '.json'), encoded(value))
                outcomes.append({'video_id': item['asset'], 'run': request['operation_id'],
                                 'receipt': publication['result'], 'prepare_seconds': publication['timing']['prepare_seconds'],
                                 'publish_seconds': publication['timing']['publish_seconds'],
                                 'client_save_seconds': publication['client_seconds'], 'trace_id': publication['trace_id'],
                                 'query_seconds': query['server_seconds'], 'database_pid': query['database_pid']})
            seal(args.output / 'trace-delivery.json', encoded(client.call('flush_traces')))
        seal(args.output / 'outcome.json', encoded({'items': outcomes, 'scale': False, 'new_model_calls': 0}))
    print(json.dumps({'output': str(args.output), 'release': release['digest']}))


if __name__ == '__main__':
    main()
