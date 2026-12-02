"""Server-resident chunk dispatch using the existing queue and native provider."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def linux_group_absent(pgid):
    """Linux kernel processes can have group zero; requested groups cannot."""
    if type(pgid) is not int or pgid <= 0:
        raise ValueError('process_group_identity')
    result = subprocess.run(['/bin/ps', '-axo', 'pid=,pgid='], capture_output=True,
                            text=True, timeout=5)
    if result.returncode or result.stderr.strip() or not result.stdout.strip():
        return False
    try:
        rows = [tuple(map(int, line.split())) for line in result.stdout.splitlines()]
        if any(len(row) != 2 or row[0] <= 0 or row[1] < 0 for row in rows):
            return False
        return all(group != pgid for _, group in rows)
    except ValueError:
        return False


def migrated_operation(migration, key, arguments, start=True):
    """Replay a positively closed old operation without re-executing it."""
    identifier = hashlib.sha256(key.encode()).hexdigest()
    old = migration['operations'].get(identifier)
    if old is None:
        return None
    if old['key'] != key or old['cleanup'].get('all_reaped') is not True:
        raise ValueError('migration_operation_cleanup')
    if arguments:
        def stable(value):
            value = json.loads(json.dumps(value))
            for field in ('base', 'owner', 'inventory', 'source_scope'):
                value.pop(field, None)
            if value.get('enrollment'):
                value['enrollment'].get('parent_claim', {}).pop('deadline', None)
            return value
        if stable(arguments) != stable(old['operation']):
            raise ValueError('migration_operation_arguments_changed')
    if old['state'] == 'complete':
        raw = Path(old['result_path']).read_bytes()
        if hashlib.sha256(raw).hexdigest() != old['result_sha256']:
            raise ValueError('migration_result_changed')
        value = json.loads(raw)
        if value.get('metadata_cleanup', {}).get('all_reaped') is not True:
            raise ValueError('migration_metadata_cleanup')
        return {'state': 'complete', 'result': value, 'controller_cleanup': old['cleanup']}
    if not start:
        return {'state': 'reaped_failed', 'controller_cleanup': old['cleanup']}
    raise ValueError('native_operation_held:prior_host_failure')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    cfg = json.loads(args.config.read_bytes())
    root = args.config.parent
    release = cfg.get('dispatch_release', cfg['native_release'])
    for name, pin in release['files'].items():
        path = Path(release['path']) / name
        if path.resolve() != path or hashlib.sha256(path.read_bytes()).hexdigest() != pin:
            raise ValueError('dispatch_release_pin')
    sys.path.insert(0, release['path'])
    from photo_geometry.chunk_native_provider import Provider, encoded
    from photo_geometry import chunk_native_provider
    try:
        from photo_geometry.local_transport import configure
    except ImportError:
        configure = None
    if configure is not None:
        configure(chunk_native_provider.Transport, chunk_native_provider.Target)
    chunk_native_provider.group_absent = linux_group_absent
    from photo_geometry.chunk_guard import save

    migration_path = root / 'migration.json'
    migration = json.loads(migration_path.read_bytes())
    if migration.get('old_writers_reaped') is not True:
        raise RuntimeError('old_writers_not_reaped')

    class MigratedProvider(Provider):
        def operation(self, key, arguments, *, start=True):
            previous = migrated_operation(migration, key, arguments, start)
            if previous is None:
                return super().operation(key, arguments, start=start)
            return previous

    provider = MigratedProvider(cfg, {})
    provider.scheduler.dispatch_disabled = cfg.get('disabled_backends', [])
    stopped = False
    def stop(signum, frame):
        nonlocal stopped
        stopped = True
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        provider.owner.context['policy_check']()
        if args.check:
            print(json.dumps({'check': 'passed', 'claims_created': 0,
                              'snapshot': provider.snapshot()}))
            return
        active = json.loads((root / 'ACTIVE').read_bytes())
        if active['migration_sha256'] != hashlib.sha256(migration_path.read_bytes()).hexdigest():
            raise ValueError('migration_activation_pin')
        while not stopped:
            try:
                before = provider.snapshot()
                free = {name: max(0, cfg['backends'][name]['offered_increment'] - before['occupied_or_unknown'][name])
                        if name in cfg['backends'] else 0 for name in cfg['registered_backends']}
                result = provider.advance(free)
                state = {'phase': 'running', 'pid': os.getpid(), 'observed': time.time(),
                         'host': os.uname().nodename, 'snapshot': result, 'mac_required': False}
            except Exception as exc:
                state = {'phase': 'retry', 'pid': os.getpid(), 'observed': time.time(),
                         'error': type(exc).__name__ + ':' + str(exc)}
            save(root / 'status.json', state)
            for _ in range(10):
                if stopped:
                    break
                time.sleep(.5)
    finally:
        cleanup = provider.close()
        save(root / 'controller-closed.json', {'observed': time.time(), **cleanup})


if __name__ == '__main__':
    main()
