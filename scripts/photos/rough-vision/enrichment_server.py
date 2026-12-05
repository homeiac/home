"""Persistent server-side JSON-line adapter over the existing authenticated SSH route.

No listener/port, service restart, credentials in requests, or client-owned queue.
One process/DB connection serves a worker session; durable results live in PG.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time
from enrichment_repository import Repository, SCHEMA, digest, prepare


def connect():
    """Use the existing server-only libpq service and client installation."""
    sys.path.insert(0, '/var/lib/household-video/coordinator-v1/pg-client/current')
    import psycopg
    os.environ['PGSERVICEFILE'] = '/etc/photo-enrichment/pg_service.conf'
    os.environ['PGPASSFILE'] = '/etc/photo-enrichment/pgpass'
    return psycopg.connect(service='photo_pipeline', connect_timeout=10, autocommit=True)


def load_saved(db, run: str, model: str, window: str) -> dict:
    """Read the immutable existing result once as write-preparation input."""
    row = db.execute(f'SELECT r.result,r.receipt_sha256,m.manifest FROM {SCHEMA}.model_results r JOIN {SCHEMA}.model_runs m USING(run) WHERE r.run=%s AND r.model=%s AND r.window_id=%s', (run, model, window)).fetchone()
    if row is None:
        raise ValueError('saved_result_missing')
    return dict(zip(('result', 'receipt_sha256', 'manifest'), row))


def saved_preparation(db, request: dict) -> dict:
    generic = load_saved(db, request['generic_run'], 'luna_generic_rough_v1', 'video-and-chunks')
    if 'candidate_stage' in request:
        value = request['candidate_stage']
        if value.get('schema') != 'general-enrichment-stages-v1' or value.get('new_model_calls') != 0:
            raise ValueError('candidate_stage_contract')
        stage = {'result': value, 'receipt_sha256': digest(value)}
    else:
        stage = load_saved(db, request['stage_run'], 'general_context_decision_specific_v1', 'video-and-clips')
    # One-time normalization of the already registered packet. No full bundle scan,
    # model rerun, media decode or repeated file hashing on publish/query/retry.
    source = Path(generic['manifest']['host_root']) / 'input.json'
    inp = json.loads(source.read_bytes())
    return prepare(request, generic, stage, inp)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--migrate', action='store_true')
    parser.add_argument('--harden-specialist-owner', action='store_true')
    args = parser.parse_args()
    with connect() as db:
        if args.migrate or args.harden_specialist_owner:
            migration = 'enrichment_keys.sql' if args.migrate else 'enrichment_keys_002.sql'
            with db.transaction():
                db.execute("SET LOCAL lock_timeout='2s'")
                db.execute(Path(__file__).with_name(migration).read_text())
            print(json.dumps({'migration': migration, 'state': 'committed', 'schema_sha256': digest(Path(__file__).with_name(migration).read_text())}), flush=True)
            return
        from enrichment_tracing import EnrichmentTelemetry
        clock = EnrichmentTelemetry()
        repository = Repository(db, clock.tracer)
        prepared = {}
        print(json.dumps({'ready': True, 'pid': os.getpid(), 'database_pid': db.info.backend_pid,
                          'telemetry_root': str(clock.root)}), flush=True)
        for line in sys.stdin:
            start = time.perf_counter()
            request = {}
            try:
                request = json.loads(line)
                op = request['op']
                trace_id = None
                timing = {}
                if op == 'save_saved':
                    with clock.span('Save enrichment', carrier=request.get('trace_context')) as span:
                        trace_id = format(span.get_span_context().trace_id, '032x')
                        with clock.span('Prepare video and chunk links'):
                            t = time.perf_counter()
                            value = saved_preparation(db, request)
                            timing['prepare_seconds'] = time.perf_counter()-t
                        t = time.perf_counter()
                        result = repository.publish(value)
                        timing['publish_seconds'] = time.perf_counter()-t
                elif op == 'prepare_saved':
                    value = saved_preparation(db, request)
                    prepared[value['run']] = value
                    result = {'operation_id': value['run'], 'request_digest': digest(value),
                              'video_id': value['video_id'], 'version_id': value['version_id'],
                              'chunks': len(value['chunks']), 'results': len(value['results'])}
                elif op == 'publish':
                    value = prepared[request['operation_id']]
                    if digest(value) != request['request_digest']:
                        raise ValueError('prepared_request_mismatch')
                    result = repository.publish(value)
                elif op == 'lookup':
                    result = repository.lookup(request['operation_id'])
                elif op == 'read':
                    result = repository.read(request['operation_id'])
                elif op == 'flush_traces':
                    from rollout_telemetry import drain
                    result = drain(clock.root.parent, budget_seconds=10)
                else:
                    raise ValueError('unknown_operation')
                print(json.dumps({'ok': True, 'result': result, 'server_seconds': time.perf_counter()-start,
                                  'database_pid': db.info.backend_pid, 'trace_id': trace_id, 'timing': timing,
                                  'request_id': request.get('request_id')}), flush=True)
            except Exception as exc:
                # Only type / SQLSTATE and controlled reason; no private SQL values.
                print(json.dumps({'ok': False, 'error': type(exc).__name__,
                                  'reason': str(exc) if isinstance(exc, (ValueError, KeyError)) else None,
                                  'sqlstate': getattr(exc, 'sqlstate', None), 'request_id': request.get('request_id')}), flush=True)


if __name__ == '__main__':
    main()
