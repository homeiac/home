"""Server-owned mailbox adapter for an optional Mac compute worker.

Canonical claims, acceptance and joins remain in the existing native owner.
This mailbox is only transport state. Missing heartbeat never proves cleanup.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import signal
import subprocess
import sys
import time


def encoded(value):
    return json.dumps(value, sort_keys=True, allow_nan=False).encode()


def pin(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    from photo_geometry.chunk_guard import save as atomic
    atomic(path, value)


def retain(path, value):
    """An acknowledged worker receipt is immutable; identical replay needs no I/O."""
    if path.exists():
        if read(path)!=value:raise ValueError('worker_receipt_replay_changed')
        return False
    save(path,value)
    return True


def identity(value):
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{32}', value):
        raise ValueError('operation_identity')
    return value


def free_slots(cfg, worker, occupied, consumed_poll, paused=False):
    requested = (worker.get('worker') == cfg['worker'] and worker.get('poll_id')
                 and worker['poll_id'] != consumed_poll)
    return max(0, cfg['slots'] - occupied) if requested and not paused else 0


def revoked(exc):
    return (isinstance(exc, PermissionError) or type(exc).__name__ == 'PolicyHold'
            or isinstance(exc, ValueError) and str(exc) in {
                'current_source_access_version', 'current_access', 'authenticated_owner',
                'chunk_not_live', 'parent_attempt_changed', 'chunk_fence'})


def linux_group_absent(pgid):
    """Kernel processes may have group zero; malformed inventories prove nothing."""
    if type(pgid) is not int or pgid <= 0:
        raise ValueError('process_group_identity')
    try:
        result = subprocess.run(['/bin/ps', '-axo', 'pid=,pgid='],
                                capture_output=True, text=True, timeout=5)
        if result.returncode or result.stderr.strip() or not result.stdout.strip():
            return False
        rows = [tuple(map(int, line.split())) for line in result.stdout.splitlines()]
        if any(len(row) != 2 or row[0] <= 0 or row[1] < 0 for row in rows):
            return False
        return all(group != pgid for _, group in rows)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def provider_type():
    from photo_geometry import chunk_native_provider
    chunk_native_provider.group_absent = linux_group_absent
    from photo_geometry.chunk_native_provider import Provider

    class MacProvider(Provider):
        def __init__(self, config):
            self.authorizations = {}
            super().__init__(config, {})
            self.mail = self.root / 'mail'
            self.mail.mkdir(mode=0o700, exist_ok=True)

        def owner_action(self, action, args):
            try:
                result = super().owner_action(action, args)
            except Exception as exc:
                if revoked(exc):
                    request = args.get('request')
                    self.cancel(str(exc), pin(request) if request else None)
                raise
            if action == 'authorize' and result.get('authorized') is True:
                self.authorizations[result['request_sha256']] = result
            elif action == 'renew':
                sha = pin(args['request'])
                # Renewal follows a fresh authorize in the same scheduler step.
                if sha in self.authorizations and result.get('deadline'):
                    self.authorizations[sha] = {**self.authorizations[sha], 'deadline': result['deadline']}
            return result

        def cancel(self, reason, request_sha=None):
            for path in self.mail.glob('*/task.json'):
                task = read(path)
                if task['kind'] != 'chunk' or request_sha and task['request_sha256'] != request_sha:
                    continue
                save(path.parent / 'authority.json', {'authorized': False,
                     'request_sha256': task['request_sha256'], 'observed': time.time(),
                     'reason': reason, 'deadline': task['request']['chunk_claim']['deadline']})

        def cache(self, enrollment, backend):
            self.owner.source_authority(enrollment)
            folder = self.mail / ('cache-' + identity(enrollment['enrollment_id']))
            folder.mkdir(mode=0o700, exist_ok=True)
            task = {'kind': 'cache', 'enrollment_id': enrollment['enrollment_id'],
                    'plan_sha256': enrollment['plan_sha256'],
                    'source': enrollment['source'], 'plan': enrollment['plan'],
                    'path': self.config['mac_cache'] + '/' + enrollment['plan']['source_sha256']}
            save(folder / 'task.json', task)
            proof_path = folder / 'ready.json'
            if not proof_path.exists():
                return {'state': 'pending'}
            proof = read(proof_path)
            expected = {'task_sha256': pin(task), 'source_sha256': task['plan']['source_sha256'],
                        'source_bytes': task['plan']['source_bytes'], 'path': task['path']}
            if any(proof.get(k) != v for k, v in expected.items()):
                raise ValueError('mac_cache_proof_binding')
            # The native runner hashes the unsealed local source before use.
            return {'state': 'ready', 'cache': {'backend': backend, 'path': task['path'],
                    'root': self.config['mac_cache'], 'source_sha256': proof['source_sha256'],
                    'source_bytes': proof['source_bytes']}}

        def run(self, request, sha, operation_id):
            folder = self.mail / identity(operation_id)
            folder.mkdir(mode=0o700, exist_ok=True)
            task = {'kind': 'chunk', 'operation_id': operation_id,
                    'request': request, 'request_sha256': sha}
            path = folder / 'task.json'
            if path.exists() and read(path) != task:
                raise ValueError('mac_task_changed')
            save(path, task)
            # Called only after Scheduler's fresh native authorize. Original
            # execution lease and this short-lived authorization both apply.
            authority = self.authorizations.get(sha)
            if not authority or authority.get('authorized') is not True:
                raise ValueError('fresh_native_authorization_required')
            save(folder / 'authority.json', {**authority, 'observed': time.time()})
            return self.observe(request, sha, operation_id)

        def observe(self, request, sha, operation_id):
            folder = self.mail / identity(operation_id)
            path = folder / 'completed.json'
            if not path.exists():
                failed = folder / 'no-return.json'
                if not failed.exists():
                    return {'compute_reaped': False}
                receipt = read(failed); cleanup = receipt['cleanup']
                if receipt['request_sha256'] != sha or cleanup['request_sha256'] != sha:
                    raise ValueError('mac_failed_task_identity')
                proof = {'schema': 'chunk-no-return-v1', 'state': 'verified_no_return',
                         'request_sha256': sha, 'operation_id': operation_id,
                         'cleanup_sha256': pin(cleanup), 'publication_ambiguity': False}
                proof_path = folder / 'no-return-proof.json'; save(proof_path, proof)
                raw = proof_path.read_bytes()
                return {'compute_reaped': True, 'cleanup': cleanup,
                        'no_return_reference': {'path': str(proof_path), 'bytes': len(raw),
                         'sha256': hashlib.sha256(raw).hexdigest()}}
            receipt = read(path)
            cleanup = receipt['cleanup']
            if (receipt['request_sha256'] != sha or cleanup['request_sha256'] != sha
                    or cleanup.get('all_reaped') is not True or cleanup.get('remaining_pids') != []):
                raise ValueError('mac_completion_identity')
            returned_path = folder / 'returned.json'
            raw = returned_path.read_bytes()
            returned_sha = hashlib.sha256(raw).hexdigest()
            if cleanup.get('return_sha256') != returned_sha:
                raise ValueError('mac_return_digest')
            return {'compute_reaped': True, 'cleanup': cleanup,
                    'return_path': str(returned_path), 'return_sha256': returned_sha,
                    'return_bytes': len(raw), 'output': str(folder / 'output')}

        def recover_parent(self, enrollment, intent, children):
            # Offline or uncertain local processes are never reassigned by age.
            # A native recovery integration must positively validate every old
            # process before transferring ownership; until then retain the claim.
            raise RuntimeError('mac_parent_requires_positive_recovery')

    return MacProvider


def poll(root, message):
    """SSH-authenticated worker exchange; no SQL or claim mutation here."""
    if set(message) != {'worker', 'observed', 'running', 'completions', 'caches'}:
        raise ValueError('worker_packet')
    cfg = read(root / 'config.json')
    if message['worker'] != cfg['worker']:
        raise ValueError('worker_identity')
    mail = root / 'mail'
    for item in message['caches']:
        folder = mail / ('cache-' + identity(item['enrollment_id']))
        task = read(folder / 'task.json')
        if item['task_sha256'] != pin(task):
            raise ValueError('cache_task_changed')
        retain(folder / 'ready.json', item)
    for item in message['completions']:
        folder = mail / identity(item['operation_id'])
        task = read(folder / 'task.json')
        if item['request_sha256'] != task['request_sha256']:
            raise ValueError('completed_task_changed')
        cleanup = item['cleanup']
        if (cleanup.get('request_sha256') != task['request_sha256']
                or type(cleanup.get('pid')) is not int or cleanup['pid'] <= 0
                or cleanup.get('all_reaped') is not True or cleanup.get('remaining_pids') != []):
            raise ValueError('positive_worker_reap_required')
        if item.get('verified_no_return') is True:
            if (folder / 'returned.json').exists() or (folder / 'completed.json').exists():
                raise ValueError('return_takes_precedence_over_absence')
            retain(folder / 'no-return.json', item)
            continue
        # The native owner verifies the uploaded inventory before accepting it.
        if not (folder / 'returned.json').is_file() or not (folder / 'output').is_dir():
            raise ValueError('return_not_uploaded')
        retain(folder / 'completed.json', item)
    save(root / 'worker.json', {**message, 'received': time.time(), 'poll_id': pin(message)})
    tasks = []
    for path in sorted(mail.glob('*/task.json')):
        folder = path.parent
        if any((folder / name).exists() for name in ('completed.json', 'ready.json', 'no-return.json')):
            continue
        task = read(path)
        if task['kind'] == 'chunk':
            authority = folder / 'authority.json'
            if not authority.exists():
                continue
            task['authority'] = read(authority)
            task['server_output'] = str(folder)
        tasks.append(task)
    return {'observed': time.time(), 'tasks': tasks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--poll', action='store_true')
    parser.add_argument('--fetch')
    parser.add_argument('--source-access')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    cfg = read(args.root / 'config.json')
    sys.path.insert(0, cfg['native_release']['path'])
    if args.check:
        from photo_geometry.chunk_owner_client import Owner
        owner = Owner(cfg['owner'])
        try:
            owner.context['policy_check']()
            from cricket.chunk_parent import eligible
            ready = eligible(owner.context)
            print(encoded({'preflight': 'passed', 'eligible_sources': len(ready),
                           'slots': cfg['slots'], 'claim_mutations': 0}).decode())
        finally:
            owner.close()
        return
    if args.fetch or args.source_access:
        identifier = identity(args.fetch or args.source_access)
        state = read(args.root / 'schedule' / 'scheduler.json')
        matches = [p['enrollment'] for p in state['parents']
                   if p['enrollment_id'] == identifier and p.get('state') == 'active']
        if len(matches) != 1:
            raise ValueError('current_source_assignment_required')
        from photo_geometry.chunk_owner_client import Owner
        owner = Owner(cfg['owner'])
        try:
            enrollment = matches[0]
            if args.source_access:
                for line in sys.stdin:
                    if json.loads(line) != {'plan_sha256':enrollment['plan_sha256']}:
                        raise ValueError('source_access_plan_changed')
                    owner.source_authority(enrollment)
                    print(encoded({'enrollment_id':identifier,'plan_sha256':enrollment['plan_sha256'],
                                   'source_sha256':enrollment['plan']['source_sha256'],
                                   'source_bytes':enrollment['plan']['source_bytes'],
                                   'authorized':True}).decode(),flush=True)
                return
            owner.source_authority(enrollment)
            with Path(enrollment['source']).open('rb') as stream:
                for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
                    owner.source_authority(enrollment)
                    sys.stdout.buffer.write(block)
            owner.source_authority(enrollment)
        finally:
            owner.close()
        return
    if args.poll:
        print(encoded(poll(args.root, json.load(sys.stdin))).decode())
        return
    provider = provider_type()(cfg)
    stopped = False
    def stop(*_):
        nonlocal stopped
        stopped = True
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    try:
        while not stopped:
            try:
                worker_path = args.root / 'worker.json'
                worker = read(worker_path) if worker_path.exists() else {}
                occupied = provider.scheduler.snapshot()['occupied_or_unknown'][cfg['backend']]
                offer_path = args.root / 'consumed-offer.json'
                consumed = read(offer_path).get('poll_id') if offer_path.exists() else None
                paused = (args.root / 'DRAIN').exists()
                # Disable recycled slots too: advance() normally refills slots
                # freed by successful/failed child reconciliation this tick.
                provider.scheduler.dispatch_disabled = [cfg['backend']] if paused else []
                free = free_slots(cfg, worker, occupied, consumed, paused)
                if worker.get('poll_id'):
                    save(offer_path, {'poll_id': worker['poll_id']})
                provider.owner.context['policy_check']()
                # A fresh Mac offer is additional capacity. Idle or preparing
                # server slots must not suppress it. Claims remain server-owned.
                if paused:
                    # Older installed schedulers lack dispatch_disabled. Their
                    # existing parent reconciliation is safe without admission.
                    for parent in list(provider.scheduler.state['parents']):
                        provider.scheduler._process_parent(parent)
                    provider.scheduler._save()
                    result = provider.scheduler.snapshot()
                else:
                    result = provider.scheduler.advance({cfg['backend']: free})
                save(args.root / 'progress.json', {'observed': time.time(), 'last_worker_contact': worker.get('received'),
                     'offered_free': free, 'scheduler': result})
            except Exception as exc:
                if revoked(exc): provider.cancel(str(exc))
                save(args.root / 'error.json', {'observed': time.time(), 'error': type(exc).__name__ + ':' + str(exc)})
            time.sleep(2)
    finally:
        provider.close()


if __name__ == '__main__':
    main()
