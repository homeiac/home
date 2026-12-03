"""Boot-persistent adapter for the existing native accepted-partition index owner."""
import argparse
from collections import defaultdict
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import sqlite3
import sys
import time

ROOT = Path('/var/lib/household-video/coordinator-v1')


class PhaseMetrics:
    """Exclusive native phase costs; bounded labels, no asset IDs or data."""
    def __init__(self, path):
        self.path=path;self.totals=defaultdict(float);self.last=defaultdict(float)
        self.stack=[];self.count=0;self.completed=0.0;self.completed_last={}

    def write(self):
        active=self.stack[-1][0] if self.stack else 'idle'
        lines=[f'household_video_index_phase_observed_timestamp_seconds {time.time()}',
               f'household_video_index_last_completed_timestamp_seconds {self.completed}',
               f'household_video_index_attempts_total {self.count}',
               f'household_video_index_current_phase{{phase="{active}"}} 1']
        for phase,value in sorted(self.totals.items()):
            lines.append(f'household_video_index_phase_seconds_total{{phase="{phase}"}} {value}')
        for phase,value in sorted(self.last.items()):
            lines.append(f'household_video_index_phase_last_seconds{{phase="{phase}"}} {value}')
        for phase,value in sorted(self.completed_last.items()):
            lines.append(f'household_video_index_completed_phase_seconds{{phase="{phase}"}} {value}')
        # Telemetry failure must not stop native acceptance or index publication.
        try:
            temp=self.path.with_suffix('.tmp');temp.write_text('\n'.join(lines)+'\n');temp.chmod(0o644);temp.replace(self.path)
        except OSError:pass

    def wrap(self, name, fn):
        def call(*args,**kwargs):
            frame=[name,0.0];self.stack.append(frame);self.write();start=time.perf_counter()
            try:return fn(*args,**kwargs)
            finally:
                elapsed=time.perf_counter()-start;self.stack.pop()
                self.last[name]+=elapsed-frame[1]
                if self.stack:self.stack[-1][1]+=elapsed
                self.write()
        return call

    def complete(self):
        for name,value in self.last.items():self.totals[name]+=value
        self.completed_last=dict(self.last);self.count+=1;self.completed=time.time();self.write()


def initial_projection_guard(runtime, migration):
    """Never replace a legacy projection with an empty server bootstrap."""
    if migration.get('old_writers_reaped') is not True:
        raise ValueError('old_index_writers_not_reaped')
    for name in ('indexed-receipt.json', 'temporal.sqlite3', 'projection-proof.json',
                 'projection-current', 'query.json'):
        path = runtime / name
        if path.exists() or path.is_symlink():
            raise ValueError('legacy_projection_requires_verified_migration:' + name)


def load_owner():
    """Reuse the exact native server owner and verified index dependencies."""
    cfg = json.loads((ROOT / 'provider-config.json').read_bytes())
    sys.path.insert(0, cfg['native_release']['path'])
    from photo_geometry.chunk_owner_client import Owner
    library = Path(os.environ.get('VIDEO_INDEX_LIBRARY', str(ROOT / 'adopter-library')))
    for name, expected in json.loads((library / 'files.json').read_bytes()).items():
        if hashlib.sha256((library / name).read_bytes()).hexdigest() != expected:
            raise ValueError('index_dependency_changed:' + name)
    owner = Owner(cfg['owner'])
    import cricket
    cricket.__path__.append(str(library / 'cricket'))
    spec = importlib.util.spec_from_file_location('cricket._selected_native_index', library / 'cricket/acceptance_index.py')
    index = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(index)
    if Path(index.__file__).resolve() != (library / 'cricket/acceptance_index.py').resolve():
        raise ValueError('index_library_import_origin')
    return owner, index


def counts(runtime):
    with sqlite3.connect((runtime / 'queue.sqlite3').as_uri() + '?mode=ro', uri=True) as db:
        return dict(db.execute('SELECT state,count(*) FROM temporal_index_outbox GROUP BY state'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    owner, index = load_owner()
    runtime = owner.context['queue'].path.parent
    if not args.check:
        timing=PhaseMetrics(Path('/var/lib/prometheus/node-exporter/household_video_index_phases.prom'))
        for name in ('validate_descriptor','verify_revision','append_delta','seal','expose'):
            setattr(index,name,timing.wrap(name,getattr(index,name)))
        for name in ('digest','checked_file'):
            setattr(index,name,timing.wrap('hash',getattr(index,name)))
        apply=timing.wrap('selection_commit_other',index.apply_one)
        version=timing.wrap('source_access',owner.context['current_version'])
        query=timing.wrap('query',index.query)
    stopped = False
    def stop(*_):
        nonlocal stopped
        stopped = True
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    def check():
        if stopped:
            raise InterruptedError('index_owner_stopped')
        owner.context['policy_check']()
    def report(state, **extra):
        index.atomic(runtime / 'index-owner-progress.json', index.encoded({
            'observed': time.time(), 'pid': os.getpid(), 'state': state,
            'outbox': counts(runtime), **extra}))
    try:
        check()
        with sqlite3.connect((runtime / 'queue.sqlite3').as_uri() + '?mode=ro', uri=True) as db:
            existing = index.head(db)
            candidates = db.execute("SELECT event,descriptor FROM temporal_index_outbox WHERE state='pending' ORDER BY accepted_at,event").fetchall()
            first = next(((event, path) for event, path in candidates if Path(path).is_file()), None)
            if first:
                native = index.native_event(db, first[0])
        if args.check:
            if existing:
                index.verify_revision(runtime, existing)
            else:
                initial_projection_guard(runtime, json.loads((ROOT / 'migration.json').read_bytes()))
            if first:
                descriptor, pin, _ = index.validate_descriptor(first[1])
                if descriptor['event'] != first[0] or pin != native[6]:
                    raise ValueError('preflight_descriptor_changed')
                if owner.context['current_version'](native[0]) != native[1]:
                    raise ValueError('preflight_source_changed')
            print(json.dumps({'preflight': 'passed', 'runtime': str(runtime),
                              'head': existing, 'available_event': first[0] if first else None,
                              'outbox': counts(runtime), 'index_writes': 0}))
            return
        if not existing:
            initial_projection_guard(runtime, json.loads((ROOT / 'migration.json').read_bytes()))
            check()
            index.bootstrap(runtime)
        with index.owner(runtime):
            report('started')
            while not stopped:
                try:
                    check()
                    timing.last.clear()
                    result = apply(runtime, version, querier=query, check=check)
                    if result:timing.complete()
                    report('indexed' if result else 'idle', result=result)
                    if result is None:
                        time.sleep(5)
                except InterruptedError:
                    if stopped:
                        break
                    raise
                except Exception as exc:
                    isolated = index.isolate_event_failure(runtime, exc)
                    report('held' if isolated else 'retry', reason=type(exc).__name__ + ':' + str(exc))
                    if not isolated:
                        time.sleep(5)
    finally:
        closure = owner.close()
        if not args.check:
            index.atomic(runtime / 'index-owner-closed.json', index.encoded({
                'observed': time.time(), 'pid': os.getpid(), **closure}))


if __name__ == '__main__':
    main()
