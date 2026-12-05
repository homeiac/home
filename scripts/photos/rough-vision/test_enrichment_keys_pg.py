"""Real PostgreSQL constraint/concurrency tests in disposable isolated schemas.

No production rows are modified. The fixture schemas are dropped in finally.
"""
import copy
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from uuid import uuid4
import enrichment_repository as repository
from enrichment_repository import Repository, chunk, digest, identifier, prepare
from enrichment_server import connect


def fixture(video: str) -> dict:
    identity = {'asset': video, 'source_sha256': 'source-' + video, 'binding_digest': 'binding-' + video}
    scopes = [{'id': 'video', 'start': 0, 'end': 2, 'frame_indices': [0]},
              {'id': 'clip-01', 'start': 0, 'end': 2, 'frame_indices': [0]}]
    generic = {'result': {**identity, 'scopes': scopes, 'context': {}, 'native_face_links': []},
               'receipt_sha256': 'generic-' + video, 'manifest': {}}
    stage = {'result': {**identity, 'generic': {'run': 'g-' + video, 'original_sha256': generic['receipt_sha256']},
                       'decisions': [{'scope': s['id'], 'start': s['start'], 'end': s['end']} for s in scopes],
                       'specific_enrichment': []}, 'receipt_sha256': 'stage-' + video}
    inp = {**identity, 'scopes': scopes, 'native_input_sha256': 'sampling', 'panels': [],
           'previous_ingest': {}, 'track_map': {}, 'tracking': {}, 'specialist_enrichment': {'results': {}}}
    request = {'video_id': video, 'generic_run': 'g-' + video, 'stage_run': 's-' + video, 'operation_id': 'linked-' + video}
    return {'prepared': prepare(request, generic, stage, inp), 'generic': generic, 'stage': stage,
            'request': request, 'input': inp}


class IsolatedConnection:
    def __init__(self, db, index):
        self.db, self.index = db, index
    def execute(self, sql, params=None):
        return self.db.execute(sql.replace('household_video_index', self.index), params)
    def transaction(self):
        return self.db.transaction()
    def pipeline(self):
        return self.db.pipeline()


def main() -> None:
    suffix = uuid4().hex[:12]
    schema, index = 'enrichment_test_' + suffix, 'index_test_' + suffix
    repository.SCHEMA = schema
    checks = []
    with connect() as db:
        from psycopg.types.json import Jsonb
        from psycopg import IntegrityError
        try:
            db.execute(f'CREATE SCHEMA {schema}; CREATE SCHEMA {index}')
            db.execute(f'''CREATE TABLE {index}.partition_data(asset text PRIMARY KEY,source_version text);
              CREATE TABLE {index}.provenance_data(asset text PRIMARY KEY,binding_digest text);
              CREATE TABLE {index}.frame_data(asset text,sample text,PRIMARY KEY(asset,sample));
              CREATE TABLE {schema}.model_runs(run text PRIMARY KEY,manifest jsonb NOT NULL);
              CREATE TABLE {schema}.model_results(run text REFERENCES {schema}.model_runs(run),model text,window_id text,result jsonb,receipt_sha256 text,PRIMARY KEY(run,model,window_id));
              CREATE TABLE {schema}.rough_visibility_results(digest text PRIMARY KEY,asset text,source_sha256 text,binding_digest text);''')
            sql = Path(__file__).with_name('enrichment_keys.sql').read_text().replace('household_video_action_evaluation', schema).replace('household_video_index', index)
            db.execute(sql)
            repo = Repository(IsolatedConnection(db, index))
            fixtures = [fixture('fixture-a'), fixture('fixture-b')]
            for f in fixtures:
                p = f['prepared']
                db.execute(f'INSERT INTO {index}.partition_data VALUES(%s,%s)', (p['video_id'],p['source_sha256']))
                db.execute(f'INSERT INTO {index}.provenance_data VALUES(%s,%s)', (p['video_id'],p['binding_digest']))
                for parent, source in zip(p['parents'], (f['generic'], f['stage'])):
                    db.execute(f'INSERT INTO {schema}.model_runs VALUES(%s,%s)', (parent['run'],Jsonb({})))
                    db.execute(f'INSERT INTO {schema}.model_results VALUES(%s,%s,%s,%s,%s)', (parent['run'],parent['model'],parent['window_id'],Jsonb(source['result']),parent['receipt_sha256']))
                receipt = repo.publish(p)
                assert repo.publish(p) == receipt
            checks.append('valid_commit_and_exact_retry')
            candidate_request = dict(fixtures[0]['request'], operation_id='candidate-fixture-a')
            candidate_request.pop('stage_run')
            candidate = prepare(candidate_request, fixtures[0]['generic'], fixtures[0]['stage'], fixtures[0]['input'])
            assert len(candidate['parents']) == 1
            assert repo.publish(candidate)['results'] == 4
            checks.append('fresh_stage_uses_registered_generic_parent')
            a, b = [f['prepared'] for f in fixtures]
            assert a['chunks'][0]['chunk_id'] != b['chunks'][0]['chunk_id']
            same = chunk(a['version_id'],a['video_id'],{'start':'0/6','end':'4/2'},'p','s')
            assert same == chunk(a['version_id'],a['video_id'],{'start':0,'end':2},'p','s')
            checks.append('same_display_label_distinct_video_and_equivalent_rationals')

            def rejected(name, action, expected=IntegrityError):
                try:
                    with db.transaction():
                        action()
                        db.execute('SET CONSTRAINTS ALL IMMEDIATE')
                except expected:
                    checks.append(name)
                else:
                    raise AssertionError(name + '_unexpectedly_accepted')

            key = (a['run'],'linked_generic_v1',a['chunks'][0]['chunk_id'])
            def wrong_chunk():
                foreign = b['chunks'][0]['chunk_id']
                db.execute(f'INSERT INTO {schema}.model_results VALUES(%s,%s,%s,%s,%s)', (a['run'],'linked_wrong_chunk',foreign,Jsonb({}),'x'))
                db.execute(f'INSERT INTO {schema}.enrichment_result_keys VALUES(%s,%s,%s,%s,%s,%s,%s)', (a['run'],'linked_wrong_chunk',foreign,a['video_id'],a['version_id'],foreign,'chunk'))
            rejected('wrong_video_chunk_fk', wrong_chunk)
            rejected('wrong_context_owner_fk', lambda: db.execute(f'INSERT INTO {schema}.result_context VALUES(%s,%s,%s,%s,%s,%s)', (*key,a['video_id'],a['version_id'],b['contexts'][0]['context_id'])))
            rejected('wrong_dependency_owner_fk', lambda: db.execute(f'INSERT INTO {schema}.result_dependencies VALUES(%s,%s,%s,%s,%s,%s,%s,%s)', (*key,a['video_id'],a['version_id'],b['run'],'linked_generic_v1','video')))
            rejected('missing_result_owner_trigger', lambda: db.execute(f'INSERT INTO {schema}.model_results VALUES(%s,%s,%s,%s,%s)', (a['run'],'linked_unowned','unowned',Jsonb({}),'x')))
            rejected('delete_result_owner_trigger', lambda: db.execute(f'DELETE FROM {schema}.enrichment_result_keys WHERE run=%s AND model=%s', (a['run'],'linked_specific_decision_v1')))
            rejected('noncanonical_time_base', lambda: db.execute(f'UPDATE {schema}.video_chunks SET time_base_den=2,start_tick=start_tick*2,end_tick=end_tick*2 WHERE chunk_id=%s', (a['chunks'][0]['chunk_id'],)))
            db.execute(f'INSERT INTO {schema}.rough_visibility_results VALUES(%s,%s,%s,%s)', ('other-specialist',b['video_id'],b['source_sha256'],b['binding_digest']))
            rejected('wrong_specialist_owner_database_guard', lambda: db.execute(f'INSERT INTO {schema}.context_references VALUES(%s,%s,%s,%s,%s,%s,%s,%s,NULL,%s)', (str(uuid4()),a['video_id'],a['version_id'],'specialist_result','test','other-specialist','x',Jsonb({}),'other-specialist')))
            db.execute(f'INSERT INTO {schema}.context_references VALUES(%s,%s,%s,%s,%s,%s,%s,%s,NULL,%s)', (str(uuid4()),b['video_id'],b['version_id'],'specialist_result','test','other-specialist','x',Jsonb({}),'other-specialist'))
            rejected('specialist_parent_owner_update_rejected', lambda: db.execute(f'UPDATE {schema}.rough_visibility_results SET asset=%s WHERE digest=%s', (a['video_id'],'other-specialist')))
            rejected('version_parent_owner_update_rejected', lambda: db.execute(f'UPDATE {schema}.video_versions SET source_sha256=%s WHERE version_id=%s', ('other',b['version_id'])))
            db.execute(f'INSERT INTO {schema}.rough_visibility_results VALUES(%s,%s,%s,%s)', ('first-link-race',b['video_id'],b['source_sha256'],b['binding_digest']))
            with db.transaction(), connect() as rival:
                db.execute(f'INSERT INTO {schema}.context_references VALUES(%s,%s,%s,%s,%s,%s,%s,%s,NULL,%s)', (str(uuid4()),b['video_id'],b['version_id'],'specialist_result','test','first-link-race','x',Jsonb({}),'first-link-race'))
                rival.execute("SET statement_timeout='2s'")
                try:
                    rival.execute(f'UPDATE {schema}.rough_visibility_results SET asset=%s WHERE digest=%s', (a['video_id'],'first-link-race'))
                except IntegrityError:
                    checks.append('first_uncommitted_context_link_owner_race_rejected')
                else:
                    raise AssertionError('first_link_owner_update_was_accepted')
            damaged = copy.deepcopy(a); damaged['run'] = 'rollback-test'; damaged['results'][-1]['contexts'] = [str(uuid4())]
            rejected('partial_write_rolls_back', lambda: repo.publish(damaged))
            assert repo.lookup('rollback-test') is None
            collision = copy.deepcopy(a); collision['results'][0]['value']['changed'] = True
            rejected('same_operation_changed_content_rejected', lambda: repo.publish(collision), ValueError)
            stale = copy.deepcopy(a); stale['run'] = 'stale-test'; stale['source_sha256'] = 'wrong'
            rejected('stale_source_atomic_rollback', lambda: repo.publish(stale), ValueError)
            assert repo.lookup('stale-test') is None

            # Simulate commit acknowledgement loss: first writer has inserted but
            # has NOT committed. A second lookup sees nothing, then retries SAME ID.
            concurrent = copy.deepcopy(a); concurrent['run'] = 'concurrent-test'
            for r in concurrent['results']:
                for parent in r['parents']:
                    if parent['run'] == a['run']: parent['run'] = concurrent['run']
            with connect() as other, ThreadPoolExecutor(max_workers=1) as executor:
                second = Repository(IsolatedConnection(other,index))
                with db.transaction():
                    first = repo.publish(concurrent)
                    assert second.lookup(concurrent['run']) is None
                    future = executor.submit(second.publish,concurrent)
                    waiting = False
                    for _ in range(100):
                        state = db.execute('SELECT wait_event_type FROM pg_stat_activity WHERE pid=%s', (other.info.backend_pid,)).fetchone()
                        if state and state[0] == 'Lock': waiting=True; break
                        time.sleep(.01)
                    assert waiting and not future.done(), 'retry_must_wait_for_uncommitted_operation'
                assert future.result(timeout=10) == first
            assert repo.lookup(concurrent['run'])['receipt'] == first
            checks.append('absent_lookup_uncommitted_rival_wait_and_lost_ack_recovery')
            assert len(repo.read(a['run'])['results']) == 4
            checks.append('database_only_query')
            # Same unchanged index-style insert replay remains possible with FKs.
            db.execute(f'INSERT INTO {index}.frame_data VALUES(%s,%s) ON CONFLICT DO NOTHING', (a['video_id'],'sample-0'))
            db.execute(f'INSERT INTO {schema}.context_references VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL)', (str(uuid4()),a['video_id'],a['version_id'],'saved_frame','native','sample-0','x',Jsonb({}),'sample-0'))
            db.execute(f'INSERT INTO {index}.frame_data VALUES(%s,%s) ON CONFLICT DO NOTHING', (a['video_id'],'sample-0'))
            checks.append('append_only_frame_replay')
            print(json.dumps({'checks': checks, 'passed': len(checks), 'production_rows_changed': 0,
                              'test_schema': schema, 'schema_sha256': digest(Path(__file__).with_name('enrichment_keys.sql').read_text())}))
        finally:
            db.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE; DROP SCHEMA IF EXISTS {index} CASCADE')


if __name__ == '__main__':
    main()
