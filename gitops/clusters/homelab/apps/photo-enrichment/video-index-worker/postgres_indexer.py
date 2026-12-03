"""Server-owned PostgreSQL indexer using the unchanged native queue/authority.

The legacy SQLite index remains an immutable migration/rollback snapshot. PG
publishes each independent partition transactionally; its receipt is acknowledged
in the native outbox only after PG commit and fresh native version/cleanup checks.
"""
import argparse
from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import signal
import sqlite3
import time

from pg_index import Postgres, SCHEMA

ROOT = Path('/var/lib/household-video/coordinator-v1')


def selected():
    spec=importlib.util.spec_from_file_location('selected_legacy_indexer',Path(__file__).with_name('indexer.py'))
    legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
    owner,native=legacy.load_owner()
    return legacy,owner,native,owner.context['queue'].path.parent


def candidates(runtime, native, known):
    with closing(sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute("SELECT o.event,o.asset,o.state FROM temporal_index_outbox o LEFT JOIN temporal_index_retries r ON r.event=o.event WHERE o.state IN ('pending','indexed') AND (r.next_try IS NULL OR r.next_try<=?) ORDER BY CASE WHEN o.state='indexed' THEN 0 ELSE 1 END,o.accepted_at,o.event",(time.time(),)).fetchall()
        for event,asset,state in rows:
            if state=='indexed' and asset in known:
                continue
            try:
                return event,native.native_event(db,event)
            except ValueError:
                continue
    return None


def apply_event(pg, runtime, native, owner, event, row, check=lambda:None, fault=lambda point:None):
    """PG commit-before-ack is replayable; no network I/O holds a native write lock."""
    asset,version,profile,attempt,output,path,pin,accepted=row
    check()
    descriptor,actual,files=native.validate_descriptor(path)
    if (actual!=pin or descriptor['event']!=event or
        descriptor['files'][str(Path(descriptor['item']['manifest']).resolve())]!=output):
        raise ValueError('postgres_descriptor_binding')
    def authority():
        check()
        if owner.context['current_version'](asset)!=version:
            raise ValueError('postgres_current_access')
        with closing(sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
            if native.native_event(db,event)!=row:
                raise ValueError('postgres_native_changed')
    authority()
    target=pg.event(event)
    if target:
        expected=dict(zip(('event','asset','source_version','profile','attempt','output_sha256','descriptor_sha256','accepted_at'),(event,asset,version,profile,attempt,output,pin,accepted)))
        if any(target[k]!=v for k,v in expected.items()):
            raise ValueError('postgres_event_replay_conflict')
    else:
        pg.import_delta((event,*row),descriptor['delta'],descriptor['item']['manifest'])
    fault('after_pg_commit')
    for p,value in files.items():
        native.unchanged(p,value['identity'])
    authority()
    result=pg.confirm(event,pin)
    if not result:
        raise ValueError('postgres_confirmation_missing')
    fault('after_pg_confirm')
    # PostgreSQL committed first. Native outbox ACK is a short idempotent CAS.
    with native.Queue(runtime/'queue.sqlite3').transaction() as db:
        if native.native_event(db,event)!=row:
            raise ValueError('postgres_ack_fence')
        state=db.execute('SELECT state FROM temporal_index_outbox WHERE event=?',(event,)).fetchone()
        if state is None or state[0] not in ('pending','indexed'):
            raise ValueError('postgres_ack_state')
        db.execute("UPDATE temporal_index_outbox SET state='indexed',revision=? WHERE event=?",('postgres:'+event,event))
        db.execute('DELETE FROM temporal_index_retries WHERE event=?',(event,))
    fault('after_native_ack')
    return {'event':event,'asset':asset,'backend':'postgresql','revision':'postgres:'+event,
            'accepted_at':accepted,'indexed_at':time.time(),'full_database_copies':0,'full_database_hashes':0}


def migrate(pg, runtime, native):
    try:
        return pg.ready()
    except (RuntimeError,ValueError):
        pass
    with closing(sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        revision=native.head(db)
    directory,_,_,checks=native.verify_revision(runtime,revision)
    pin=checks[str(directory/'temporal.sqlite3')]['sha256']
    result=pg.bootstrap(directory/'temporal.sqlite3',revision,pin,Path(__file__).with_name('postgres_schema.sql'))
    for p,value in checks.items():
        native.unchanged(p,value['identity'])
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--migrate',action='store_true')
    p.add_argument('--check',action='store_true')
    p.add_argument('--query-asset')
    p.add_argument('--once',action='store_true')
    args=p.parse_args()
    legacy,owner,native,runtime=selected();pg=Postgres()
    try:
        if args.migrate:
            print(json.dumps(migrate(pg,runtime,native)));return
        if args.query_asset:
            print(json.dumps(pg.query_asset(args.query_asset)));return
        baseline=pg.ready()
        if args.check:
            print(json.dumps({'backend':'postgresql','baseline':baseline,'native_writes':0}));return
        stopped=False
        def stop(*_):
            nonlocal stopped
            stopped=True
        signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
        def check():
            if stopped:raise InterruptedError('postgres_index_stopped')
            owner.context['policy_check']()
        metrics=legacy.PhaseMetrics(Path('/var/lib/prometheus/node-exporter/household_video_index_phases.prom'))
        owner.context['current_version']=metrics.wrap('source_access',owner.context['current_version'])
        native.validate_descriptor=metrics.wrap('validate_descriptor',native.validate_descriptor)
        pg.import_delta=metrics.wrap('postgres_insert',pg.import_delta)
        pg.confirm=metrics.wrap('postgres_confirm',pg.confirm)
        pg.event=metrics.wrap('postgres_lookup',pg.event)
        # Emit explicit zeros for removed full-file work, retaining Grafana names.
        for phase in ('hash','append_delta','verify_revision','seal','query','expose'):
            metrics.totals[phase]=0.0
        def report(state,**extra):
            native.atomic(runtime/'index-owner-progress.json',native.encoded({
                'observed':time.time(),'pid':os.getpid(),'state':state,'backend':'postgresql',
                'outbox':legacy.counts(runtime),**extra}))
        with native.owner(runtime):
            known=pg.assets()
            # Readers use the named PG schema; the old file snapshot is retained.
            native.atomic(runtime/'index-backend.json',native.encoded({'backend':'postgresql',
                'database':'photo_enrichment','schema':SCHEMA,'selected_at':time.time(),
                'legacy_snapshot':str((runtime/'projection-current').resolve()),
                'baseline_revision':baseline['baseline_revision'],'requires_current_source_access':True}))
            report('started')
            while not stopped:
                check();work=candidates(runtime,native,known)
                if work is None:
                    report('idle')
                    if args.once:return
                    time.sleep(2);continue
                event,row=work
                try:
                    metrics.last.clear()
                    metrics.last.update({phase:0.0 for phase in ('hash','append_delta','verify_revision','seal','query','expose')})
                    result=metrics.wrap('selection_commit_other',apply_event)(pg,runtime,native,owner,event,row,check)
                    metrics.complete();known.add(row[0]);report('indexed',result=result)
                    if args.once:return
                except InterruptedError:
                    if stopped:break
                    raise
                except Exception as exc:
                    if isinstance(exc,(ValueError,KeyError,FileNotFoundError)):
                        exc.index_event=event
                    isolated=native.isolate_event_failure(runtime,exc)
                    report('held' if isolated else 'retry',reason=type(exc).__name__+':'+str(exc))
                    if not isolated:time.sleep(5)
    finally:
        owner.close()


if __name__=='__main__':
    main()
