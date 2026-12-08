"""Exercise the general queue with real concurrent PostgreSQL transactions.

All writes are in unique disposable schemas. Existing campaign rows, workers,
media and model providers are never modified or invoked.
"""
import argparse
import copy
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from uuid import uuid4

import enrichment_repository as repository
import general_scale_queue as queue
import rollout_store as store
from enrichment_repository import Repository, chunk, digest
from enrichment_server import connect
from general_summary_revision import attach_revision, impact_decision, plan_revision
from test_enrichment_keys_pg import IsolatedConnection, fixture


def verify_incremental(q, db, schema, index) -> list[str]:
    """Exercise draft/review/final publication through the existing leased queue."""
    p = fixture('incremental-video')['prepared']
    asset = p['video_id']
    db.execute(f'INSERT INTO {index}.partition_data VALUES(%s,%s)', (asset, p['source_sha256']))
    db.execute(f'INSERT INTO {index}.provenance_data VALUES(%s,%s)', (asset, p['binding_digest']))
    db.execute(f'INSERT INTO {schema}.rough_campaign_sources VALUES(%s,%s,%s,%s,%s,%s,NULL,%s)',
               (q.profile, asset, 'native-v1', p['source_sha256'], p['binding_digest'], 'pending', time.time()))
    binding = {'asset':asset,'source_version':'native-v1','source_sha256':p['source_sha256'],
               'binding_digest':p['binding_digest']}
    def payload(scope, **extra):
        return {**binding, 'scope_id':scope, 'input_digest':digest([scope, extra]), **extra}

    def claim(kind, data):
        task_id = q.task(asset, kind, data['scope_id'], data)
        return q.claim('fixture-worker', kind, task_id, 60, task_id)

    prepare = claim('general_prepare', payload('source'))
    admitted = q.prepared(prepare, 'source-packet',
                          [{'scope':name, 'payload':payload(name)} for name in ('first','repeat','change','withheld')],
                          {'parent':'fixture'})
    ids = dict(zip(('first','repeat','change','withheld'), admitted['child_ids']))
    preparation_id = digest([admitted['parent_digest'], admitted['child_ids']])

    def complete_chunk(name, description, start):
        task_id = ids[name]
        task = q.claim('fixture-worker', 'general_chunk', task_id, 60, task_id)
        bounds = {'id':name,'start':start,'end':start + 2}
        key = chunk(p['version_id'], asset, bounds, 'incremental-fixture', 'native-v1')
        prepared = {**p, 'run':'general-'+task_id, 'parents':[], 'chunks':[key],
                    'scope_id':name, 'input_digest':task['payload']['input_digest'], 'new_model_calls':1}
        scope = {**bounds, 'frame_indices':list(range(start, start+4)), 'description':{'value':description,'usable_confidence':0.8}}
        prepared['results'] = [dict(model='linked_generic_v1', window_id=key['chunk_id'], chunk_id=key['chunk_id'],
            scope_kind='chunk', value={'scope':scope}, contexts=[], parents=[])]
        q.provider_start(task, 'test-provider-digest', 'test-host')
        q.finish(task, prepared, 'test-provider-digest')

    def summary_task():
        with q.db.transaction():
            assert q.lock_summary_source(asset)
            state = q.terminal_children(asset, include_pending=True)
            blocked, prior = q.prior_summary(asset, preparation_id)
            assert not blocked
            revision = plan_revision(state['children'], prior)
            assert revision
            task = claim('general_video', payload('video', children=state['children'],
                         summary_revision=revision, summary_preparation_id=preparation_id))
        return task, revision, state['children']

    complete_chunk('repeat', 'The runner crosses the finish line', 10)
    task, revision, children = summary_task()
    assert revision['mode'] == 'initial' and not revision['final']
    assert [child['scope'] for child in children if child['status'] == 'complete'] == ['repeat']
    assert q.prior_summary(asset, preparation_id) == (True, None)
    initial = {**p, 'run':'general-'+task['id'], 'parents':[], 'chunks':[], 'scope_id':'video',
               'input_digest':task['payload']['input_digest'], 'new_model_calls':1}
    initial['results'] = copy.deepcopy([row for row in p['results'] if row['scope_kind'] == 'video'])
    initial['results'][0]['value']['scope']['description'] = {'value':'Original prose','usable_confidence':0.8}
    attach_revision(initial, children, revision, impact_decision({}, revision))
    q.provider_start(task, 'draft-provider', 'test-host')
    assert q.finish(task, initial, 'draft-provider')['new_model_calls'] == 1
    assert db.execute(f'SELECT status FROM {schema}.rough_campaign_sources WHERE asset=%s',(asset,)).fetchone()[0]=='running'

    complete_chunk('first', 'The runner crosses the finish line', 0)
    task, revision, children = summary_task()
    assert revision['mode'] == 'carry' and not revision['final']
    unchanged = q.carry_summary(task, task['payload'], model_calls=0)
    attach_revision(unchanged, children, revision, impact_decision({}, revision))
    assert q.finish(task, unchanged, task['payload']['input_digest'])['new_model_calls'] == 0
    assert q.finish(task, unchanged, task['payload']['input_digest'])['new_model_calls'] == 0

    complete_chunk('change', 'The runner stops before the finish line', 20)
    task, revision, children = summary_task()
    assert revision['mode'] == 'review' and revision['candidate_scopes'] == ['change']
    updated = copy.deepcopy(initial)
    updated.update(run='general-'+task['id'], input_digest=task['payload']['input_digest'])
    # Material decisions replace prose, while the child receipt set stays exact.
    updated['results'] = copy.deepcopy([row for row in p['results'] if row['scope_kind'] == 'video'])
    updated['results'][0]['value']['scope']['description'] = {'value':'Corrected prose'}
    decision = {'decision':'material','chunk_scopes':['change'],'reason':'New evidence changes the ending'}
    attach_revision(updated, children, revision, impact_decision({'summary_impact':decision}, revision))
    q.provider_start(task, 'review-provider', 'test-host')
    assert q.finish(task, updated, 'review-provider')['new_model_calls'] == 1
    db.execute(f"UPDATE {schema}.rough_tasks SET status='withheld' WHERE id=%s", (ids['withheld'],))
    assert asset in q.terminal_summary_sources()
    task, revision, children = summary_task()
    assert asset not in q.terminal_summary_sources()
    assert revision['mode'] == 'carry' and revision['final']
    final = q.carry_summary(task, task['payload'], model_calls=0)
    attach_revision(final, children, revision, impact_decision({}, revision))
    summary = final['results'][0]
    assert summary['value']['scope']['description']['value'] == 'Corrected prose'
    assert summary['model'] == 'linked_generic_v1'
    assert {parent['window_id'] for parent in summary['parents'] if parent['model']=='linked_generic_v1'} == {
        child['chunk_id'] for child in children if child['status']=='complete'}
    with db.transaction(force_rollback=True):
        newer = claim('general_prepare', payload('source', revision='new'))
        q.prepared(newer, 'replacement-packet', [{'scope':'new', 'payload':payload('new')}],
                   {'parent':'replacement'})
        try:
            q.finish(task, final, task['payload']['input_digest'])
        except ValueError as error:
            assert str(error) == 'summary_preparation_changed'
        else:
            raise AssertionError('An older draft must not finalize a replacement preparation')
    assert q.finish(task, final, task['payload']['input_digest'])['new_model_calls'] == 0
    assert db.execute(f'SELECT status FROM {schema}.rough_campaign_sources WHERE asset=%s',(asset,)).fetchone()[0]=='complete'
    assert db.execute(f"""SELECT count(*) FROM {schema}.enrichment_result_keys
        WHERE video_id=%s AND window_id='video' AND model='linked_generic_v1'""",(asset,)).fetchone()[0]==1
    return ['out_of_order_draft_excluded_from_final_counts','unchanged_chunk_zero_model_replay',
            'material_correction_preserved_by_final_coverage_receipt', 'replacement_preparation_blocks_old_final']



def main(connect_db=connect) -> None:
    suffix = uuid4().hex[:12]
    schema, index = 'general_queue_test_' + suffix, 'general_index_test_' + suffix
    repository.SCHEMA = queue.SCHEMA = store.SCHEMA = schema
    checks = []
    with connect_db() as db:
        try:
            db.execute(f'CREATE SCHEMA {schema}; CREATE SCHEMA {index}')
            db.execute(f'''CREATE TABLE {index}.partition_data(asset text PRIMARY KEY,source_version text);
                CREATE VIEW {index}.partitions AS SELECT * FROM {index}.partition_data;
                CREATE TABLE {index}.provenance_data(asset text PRIMARY KEY,binding_digest text);
                CREATE TABLE {index}.frame_data(asset text,sample text,PRIMARY KEY(asset,sample));
                CREATE TABLE {schema}.model_runs(run text PRIMARY KEY,manifest jsonb NOT NULL);
                CREATE TABLE {schema}.model_results(run text REFERENCES {schema}.model_runs(run),model text,window_id text,result jsonb,receipt_sha256 text,PRIMARY KEY(run,model,window_id));
                CREATE TABLE {schema}.rough_visibility_results(digest text PRIMARY KEY,asset text,source_sha256 text,binding_digest text);''')
            db.execute(Path(__file__).with_name('enrichment_keys.sql').read_text()
                       .replace('household_video_action_evaluation',schema).replace('household_video_index',index))
            isolated = IsolatedConnection(db,index)
            store.setup(isolated)
            q = queue.GeneralQueue(isolated,'general-test')
            parents = {}
            for video in ('video-a','video-b'):
                p = fixture(video)['prepared']
                parents[video] = p
                db.execute(f'INSERT INTO {index}.partition_data VALUES(%s,%s)',(video,p['source_sha256']))
                db.execute(f'INSERT INTO {index}.provenance_data VALUES(%s,%s)',(video,p['binding_digest']))
                db.execute(f'INSERT INTO {schema}.rough_campaign_sources VALUES(%s,%s,%s,%s,%s,%s,NULL,%s)',
                    ('general-test',video,'native-v1',p['source_sha256'],p['binding_digest'],'pending',time.time()))
            def payload(video,scope):
                return {'asset':video,'source_version':'native-v1','source_sha256':parents[video]['source_sha256'],
                        'binding_digest':parents[video]['binding_digest'],'scope_id':scope,'input_digest':digest([video,scope])}
            prep_id = q.task('video-a','general_prepare','source',payload('video-a','source'))
            prep = q.claim('preparer','general_prepare','claim-prep',60)
            assert prep['id'] == prep_id
            admitted = q.prepared(prep,'parent-input',[
                {'scope':'clip-01','payload':payload('video-a','clip-01')}],{'parent_input':'pinned-parent'})
            assert q.prepared(prep,'parent-input',[{'scope':'clip-01','payload':payload('video-a','clip-01')}],
                              {'parent_input':'pinned-parent'}) == admitted
            checks.append('prepare_and_children_atomic_exact_replay')

            def concurrent_claim(request):
                with connect_db() as other:
                    return queue.GeneralQueue(IsolatedConnection(other,index),'general-test').claim(
                        'worker','general_chunk',request,60)
            with ThreadPoolExecutor(max_workers=2) as pool:
                claims = list(pool.map(concurrent_claim,['same-request','same-request']))
            assert claims[0]['id'] == claims[1]['id'] and claims[0]['lease'] == claims[1]['lease']
            assert db.execute(f'SELECT count(*) FROM {schema}.rough_attempts WHERE task=%s',(claims[0]['id'],)).fetchone()[0] == 1
            checks.append('concurrent_lost_claim_ack_same_attempt')
            task = claims[0]
            assert q.claim('other','general_chunk','different-request',60) is None
            checks.append('exclusive_chunk_claim')
            assert q.provider_start(task,'provider-packet','Mac')['may_execute']
            assert not q.provider_start(task,'provider-packet','Mac')['may_execute']
            checks.append('provider_start_replay_never_resubmits')

            def rejects(name, action):
                try:
                    action()
                except ValueError:
                    checks.append(name)
                else:
                    raise AssertionError(name)
            rejects('changed_provider_packet_rejected',lambda:q.provider_start(task,'changed','Mac'))
            p = copy.deepcopy(parents['video-a'])
            p.update(run='general-'+task['id'],parents=[],scope_id='clip-01',input_digest=task['payload']['input_digest'],
                     new_model_calls=1,scale=True)
            p['results'] = [r for r in p['results'] if r['scope_kind']=='chunk']
            for r in p['results']:
                r['parents'] = []
            wrong = copy.deepcopy(p);wrong['scope_id']='other-clip'
            rejects('same_video_wrong_scope_rejected',lambda:q.finish(task,wrong,'provider-packet'))
            wrong = copy.deepcopy(p);wrong['input_digest']='other-input'
            rejects('same_video_wrong_input_rejected',lambda:q.finish(task,wrong,'provider-packet'))

            class CrashAfterInsert:
                def publish(self, value):
                    Repository(isolated).publish(value)
                    raise ValueError('simulated_finish_crash')
            crash = queue.GeneralQueue(isolated,'general-test',CrashAfterInsert())
            rejects('finish_transaction_rollback',lambda:crash.finish(task,p,'provider-packet'))
            assert Repository(isolated).lookup(p['run']) is None
            assert db.execute(f'SELECT status FROM {schema}.rough_tasks WHERE id=%s',(task['id'],)).fetchone()[0]=='running'
            receipt = q.finish(task,p,'provider-packet')
            assert receipt['new_model_calls']==1 and receipt['scale'] is True
            assert q.finish(task,p,'provider-packet') == receipt
            checks.append('commit_lost_reply_exact_finish_replay')
            changed = copy.deepcopy(p);changed['results'][0]['value']['changed']=True
            rejects('changed_finish_content_rejected',lambda:q.finish(task,changed,'provider-packet'))
            joined = q.terminal_children('video-a')
            assert len(joined['children'])==1 and joined['children'][0]['run']==p['run']
            assert q.terminal_children('video-b') is None
            checks.append('source_local_join_exact_child_revision')

            # Another source remains schedulable despite one ambiguous provider.
            q.task('video-a','general_chunk','clip-02',payload('video-a','clip-02'))
            held = q.claim('held-worker','general_chunk','held-claim',60)
            q.provider_start(held,'held-packet','Mac')
            db.execute(f'UPDATE {schema}.rough_tasks SET deadline=0 WHERE id=%s',(held['id'],))
            assert q.expire()==1
            q.task('video-b','general_chunk','clip-01',payload('video-b','clip-01'))
            other = q.claim('free-worker','general_chunk','free-claim',60)
            assert other['asset']=='video-b'
            checks.append('ambiguous_provider_held_sibling_keeps_running')
            # A newer source gets a different immutable work key, despite same label.
            newer = payload('video-a','clip-01');newer['source_version']='native-v2';newer['input_digest']='new-input'
            new_id = q.task('video-a','general_chunk','clip-01',newer)
            assert new_id != task['id']
            checks.append('source_revision_changes_work_identity')
            # Old claim replay must not masquerade as a replacement live lease.
            db.execute(f'UPDATE {schema}.rough_tasks SET lease=%s WHERE id=%s',('replacement-lease',other['id']))
            replay = q.claim('free-worker','general_chunk','free-claim',60)
            assert replay['status']=='superseded_attempt' and replay['current_attempt'] is False
            checks.append('old_claim_replay_marks_replaced_attempt')
            # GPS intake uses the SAME task/lease path on competing hosts.
            q.task('video-a','general_backfill','gps-backfill',payload('video-a','gps-backfill'))
            q.task('video-b','general_backfill','gps-backfill',payload('video-b','gps-backfill'))
            def intake(host):
                with connect_db() as other:
                    return queue.GeneralQueue(IsolatedConnection(other,index),'general-test').claim(
                        host,'general_backfill','same-stage-request',60)
            with ThreadPoolExecutor(max_workers=2) as pool:
                intake_claims=list(pool.map(intake,['Mac','Piglet']))
            assert len({t['asset'] for t in intake_claims})==2
            checks.append('backfill_skip_locked_distinct_cross_host_ownership')
            for owned in intake_claims:
                result={'asset':owned['asset'],'status':'skipped_no_saved_location'}
                assert q.finish_backfill(owned,result)==result
                before=db.execute(f'SELECT updated FROM {schema}.rough_tasks WHERE id=%s',(owned['id'],)).fetchone()
                assert q.finish_backfill(owned,result)==result
                assert before==db.execute(f'SELECT updated FROM {schema}.rough_tasks WHERE id=%s',(owned['id'],)).fetchone()
                replay=q.claim(owned['owner'],'general_backfill','same-stage-request',60)
                assert replay['lease']==owned['lease'] and replay['status']=='complete'
            checks.append('backfill_saved_reply_replay_preserves_resolution_clock')
            checks.extend(verify_incremental(q, db, schema, index))
            print(json.dumps({'checks':checks,'count':len(checks),'models_called':0,'production_rows_modified':0,
                              'queue_sha256':digest(Path(queue.__file__).read_text())}))
        finally:
            db.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE; DROP SCHEMA IF EXISTS {index} CASCADE')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-socket', type=Path, help='Use a disposable local PostgreSQL server')
    parser.add_argument('--port', type=int, default=5432)
    args = parser.parse_args()
    if args.local_socket:
        import psycopg
        main(lambda: psycopg.connect(dbname='postgres', host=str(args.local_socket),
                                     port=args.port, autocommit=True))
    else:
        main()
