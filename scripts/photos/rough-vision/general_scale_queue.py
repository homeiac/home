"""General-profile handlers over the existing Piglet rough task/attempt tables.

This module owns no daemon, scheduler, credentials or worker processes. Callers
use the existing persistent server connection. All transitions are short PG
transactions; computation and provider calls happen outside them.
"""
import time
from uuid import UUID, uuid5
from typing import Any

from enrichment_repository import Repository, SCHEMA, digest
from general_summary_revision import DRAFT_MODELS, TERMINAL

KINDS = ('general_prepare', 'general_chunk', 'general_video', 'general_backfill')
NS = UUID('0a89ce43-67e4-44dc-bdc8-60d94f86aeca')


class GeneralQueue:
    """Add domain task handlers without touching another profile's claims."""
    def __init__(self, db: Any, profile: str, repository: Repository | None = None):
        if not profile.startswith('general-'):
            raise ValueError('general_profile_required')
        self.db, self.profile = db, profile
        self.repository = repository or Repository(db)

    def task(self, asset: str, kind: str, scope: str, payload: dict) -> str:
        """Insert immutable work identity; reject a changed input under the same ID."""
        from psycopg.types.json import Jsonb
        if kind not in KINDS:
            raise ValueError('general_task_kind')
        if payload.get('asset') != asset or payload.get('scope_id') != scope:
            raise ValueError('task_payload_owner_scope')
        revision = {k:payload[k] for k in ('source_version','source_sha256','binding_digest','input_digest')}
        stored_scope = scope + '@' + digest(revision)
        key = digest({'profile':self.profile, 'asset':asset, 'kind':kind, 'scope':stored_scope})
        row = self.db.execute(f'''INSERT INTO {SCHEMA}.rough_tasks
            (id,profile,asset,kind,scope,payload,status,queued,updated)
            VALUES(%s,%s,%s,%s,%s,%s,'pending',%s,%s)
            ON CONFLICT(id) DO UPDATE SET id=excluded.id
            RETURNING payload''', (key,self.profile,asset,kind,stored_scope,Jsonb(payload),time.time(),time.time())).fetchone()
        if digest(row[0]) != digest(payload):
            raise ValueError('task_input_conflict')
        return key

    def source_current(self, asset: str, payload: dict | None = None) -> bool:
        row = self.db.execute(f'''SELECT c.source_sha256,c.binding_digest,p.source_version,b.binding_digest,c.source_version
            FROM {SCHEMA}.rough_campaign_sources c
            LEFT JOIN household_video_index.partition_data p ON p.asset=c.asset
            LEFT JOIN household_video_index.provenance_data b ON b.asset=c.asset
            WHERE c.profile=%s AND c.asset=%s''', (self.profile,asset)).fetchone()
        return bool(row and row[0] and row[:2] == row[2:4] and
                    (payload is None or (row[:2] == (payload['source_sha256'],payload['binding_digest'])
                                         and row[4] == payload['source_version'])))

    def claim(self, owner: str, kind: str, claim_id: str, lease_seconds: float, task_id: str | None = None) -> dict | None:
        """Retry the same claim ID after reply loss; never silently claim a sibling."""
        from psycopg.types.json import Jsonb
        if kind not in KINDS or not owner or not claim_id or lease_seconds <= 0:
            raise ValueError('invalid_claim')
        lease = str(uuid5(NS, digest([self.profile,owner,kind,claim_id,task_id])))
        with self.db.transaction():
            # Serialize simultaneous retries, including the interval before the
            # first attempt row exists. Other request IDs do not share this lock.
            self.db.execute('SELECT pg_advisory_xact_lock(%s)', (int(digest(lease)[:15],16),))
            prior = self.db.execute(f'''SELECT t.id,t.asset,t.kind,t.scope,t.payload,t.status,t.deadline,a.receipt,t.lease
                FROM {SCHEMA}.rough_attempts a JOIN {SCHEMA}.rough_tasks t ON t.id=a.task
                WHERE a.lease=%s AND t.profile=%s AND a.owner=%s''', (lease,self.profile,owner)).fetchone()
            if prior:
                result = self._claim_result(prior[:8],lease,owner,True)
                result['current_attempt'] = prior[8] == lease
                if not result['current_attempt']:
                    result['status'] = 'superseded_attempt'
                return result
            while True:
                row = self.db.execute(f'''SELECT id,asset,kind,scope,payload,status,deadline
                    FROM {SCHEMA}.rough_tasks WHERE profile=%s AND kind=%s AND status='pending'
                    AND (%s::text IS NULL OR id=%s)
                    ORDER BY queued,id FOR UPDATE SKIP LOCKED LIMIT 1''', (self.profile,kind,task_id,task_id)).fetchone()
                if row is None:
                    return None
                if not self.source_current(row[1],row[4]):
                    self.db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='superseded',reason='source_changed',updated=%s WHERE id=%s", (time.time(),row[0]))
                    if not self.source_current(row[1]):
                        self.db.execute(f"UPDATE {SCHEMA}.rough_campaign_sources SET status='superseded',reason='source_changed',updated=%s WHERE profile=%s AND asset=%s", (time.time(),self.profile,row[1]))
                    continue
                now = time.time()
                receipt = {'claim_id':claim_id, 'provider_started':False}
                self.db.execute(f'''UPDATE {SCHEMA}.rough_tasks SET status='running',attempt=attempt+1,
                    owner=%s,lease=%s,deadline=%s,updated=%s WHERE id=%s''', (owner,lease,now+lease_seconds,now,row[0]))
                self.db.execute(f'INSERT INTO {SCHEMA}.rough_attempts VALUES(%s,%s,%s,%s,%s,%s,%s)',
                    (lease,row[0],owner,now,now,'running',Jsonb(receipt)))
                return self._claim_result((*row[:5],'running',now+lease_seconds,receipt),lease,owner,False)

    @staticmethod
    def _claim_result(row: tuple, lease: str, owner: str, replay: bool) -> dict:
        return dict(zip(('id','asset','kind','scope','payload','status','deadline','attempt_receipt'),row)) | {
            'scope':row[4]['scope_id'], 'lease':lease, 'owner':owner,
            'replayed_claim':replay, 'current_attempt':True}

    def owned(self, task: dict, allow_held: bool = False, *, allow_complete: bool = False) -> tuple:
        row = self.db.execute(f'''SELECT t.asset,t.kind,t.scope,t.payload,t.status,t.deadline,a.receipt
            FROM {SCHEMA}.rough_tasks t JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
            WHERE t.id=%s AND t.profile=%s AND t.lease=%s AND t.owner=%s FOR UPDATE OF t,a''',
            (task['id'],self.profile,task['lease'],task['owner'])).fetchone()
        states = ('running','reconciliation_required') if allow_held else ('running',)
        if allow_complete:
            states += ('complete',)
        if not row or row[4] not in states:
            raise ValueError('attempt_not_owned')
        if not allow_held and row[5] < time.time():
            raise ValueError('lease_expired')
        if row[4] != 'complete' and not self.source_current(row[0],row[3]):
            raise ValueError('source_changed')
        return (*row[:2],row[3]['scope_id'],*row[3:])

    def renew(self, task: dict, lease_seconds: float) -> None:
        if lease_seconds <= 0:
            raise ValueError('invalid_lease')
        with self.db.transaction():
            self.owned(task)
            self.db.execute(f'UPDATE {SCHEMA}.rough_tasks SET deadline=%s,updated=%s WHERE id=%s',
                            (time.time()+lease_seconds,time.time(),task['id']))

    def finish_backfill(self, task: dict, result: dict) -> dict:
        """Save a GPS preflight/admission receipt under the ordinary attempt lease."""
        from psycopg.types.json import Jsonb
        with self.db.transaction():
            prior = self.db.execute(f'''SELECT t.status,a.receipt FROM {SCHEMA}.rough_tasks t
                JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
                WHERE t.id=%s AND t.profile=%s AND t.lease=%s AND t.owner=%s FOR UPDATE OF t,a''',
                (task['id'],self.profile,task['lease'],task['owner'])).fetchone()
            if prior and prior[0]=='complete':
                if prior[1].get('backfill') != result:raise ValueError('backfill_receipt_conflict')
                return prior[1]['backfill']
            row=self.owned(task,allow_held=True)
            if row[1]!='general_backfill' or result['asset']!=row[0]:
                raise ValueError('backfill_receipt_owner')
            if result['status'] not in ('prepared','skipped_no_saved_location','identity_refreshed','identity_summary_changed'):
                raise ValueError('backfill_receipt_status')
            now=time.time()
            self.db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='complete',result_digest=%s,updated=%s WHERE id=%s",
                            (digest(result),now,task['id']))
            self.db.execute(f"UPDATE {SCHEMA}.rough_attempts SET status='complete',receipt=%s,updated=%s WHERE lease=%s",
                            (Jsonb({**row[6],'backfill':result}),now,task['lease']))
            if result['status'] in ('skipped_no_saved_location','identity_refreshed','identity_summary_changed'):
                self.db.execute(f"UPDATE {SCHEMA}.rough_campaign_sources SET status='complete',reason=%s,updated=%s WHERE profile=%s AND asset=%s",
                                (result['status'],now,self.profile,row[0]))
        return result

    def provider_start(self, task: dict, request_digest: str, host: str) -> dict:
        """Only a freshly acknowledged start permits a call; lost ACK holds it."""
        from psycopg.types.json import Jsonb
        with self.db.transaction():
            row = self.owned(task)
            if (row[1] not in ('general_chunk','general_video') or
                    (row[3].get('summary_revision') or {}).get('mode') == 'carry'):
                raise ValueError('provider_task_kind')
            receipt = row[6]
            if receipt.get('provider_started'):
                if receipt['provider_request_digest'] != request_digest:
                    raise ValueError('provider_request_conflict')
                return {'may_execute':False, 'reason':'provider_start_already_recorded_reconcile_only'}
            receipt = {**receipt,'provider_started':True,'provider_request_digest':request_digest,
                       'physical_host':host,'provider_started_at':time.time()}
            self.db.execute(f'UPDATE {SCHEMA}.rough_attempts SET receipt=%s,updated=%s WHERE lease=%s',
                            (Jsonb(receipt),time.time(),task['lease']))
        return {'may_execute':True, 'request_digest':request_digest}

    def finish(self, task: dict, prepared: dict, request_digest: str, *, host: str | None = None) -> dict:
        """Commit typed results and completion together; exact ACK replay is cheap."""
        from psycopg.types.json import Jsonb
        content = digest(prepared)
        with self.db.transaction():
            prior = self.db.execute(f'''SELECT t.status,a.receipt FROM {SCHEMA}.rough_tasks t
                JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
                WHERE t.id=%s AND t.profile=%s AND t.lease=%s AND t.owner=%s FOR UPDATE OF t,a''',
                (task['id'],self.profile,task['lease'],task['owner'])).fetchone()
            if prior and prior[0] == 'complete':
                if prior[1].get('prepared_digest') != content or prior[1].get('provider_request_digest') != request_digest:
                    raise ValueError('finish_content_conflict')
                return prior[1]['publication']
            row = self.owned(task,allow_held=True)
            if row[1] not in ('general_chunk','general_video') or row[0] != prepared['video_id']:
                raise ValueError('finish_owner_or_kind')
            if prepared.get('scope_id') != row[2] or prepared.get('input_digest') != row[3]['input_digest']:
                raise ValueError('finish_scope_input')
            if any(prepared[k] != row[3][k] for k in ('source_sha256','binding_digest')):
                raise ValueError('finish_source_revision')
            if row[1] == 'general_video' and prepared['results'][0]['value'].get('child_revisions') != row[3]['children']:
                raise ValueError('finish_summary_membership')
            revision = row[3].get('summary_revision')
            carry = revision is not None and revision['mode'] == 'carry'
            if carry:
                if prepared['new_model_calls'] or request_digest != row[3]['input_digest'] or row[6].get('provider_started'):
                    raise ValueError('coverage_revision_provider_binding')
            elif not row[6].get('provider_started') or row[6]['provider_request_digest'] != request_digest:
                raise ValueError('provider_not_started')
            if revision:
                if not self.lock_summary_source(row[0]):
                    raise ValueError('summary_source_not_running')
                latest = self.latest_preparation(row[0])
                if not latest or digest([latest['parent_digest'], latest['child_ids']]) != row[3]['summary_preparation_id']:
                    raise ValueError('summary_preparation_changed')
                metadata = prepared['results'][0]['value']['summary_revision']
                if {key: metadata[key] for key in revision} != revision:
                    raise ValueError('finish_revision_binding')
                model = 'linked_generic_v1'
                if not revision['final']:
                    model = DRAFT_MODELS[model]
                if prepared['results'][0]['model'] != model:
                    raise ValueError('finish_revision_model')
            # Operation identity is the durable task; retries cannot mint outputs.
            if prepared['run'] != 'general-' + task['id']:
                raise ValueError('operation_task_identity')
            result = self.repository.publish(prepared)
            receipt = {**row[6],'prepared_digest':content,'publication':result,
                       'provider_request_digest':request_digest}
            if carry and host:
                receipt['physical_host'] = host
            self.db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='complete',result_digest=%s,updated=%s WHERE id=%s",
                            (content,time.time(),task['id']))
            self.db.execute(f"UPDATE {SCHEMA}.rough_attempts SET status='complete',receipt=%s,updated=%s WHERE lease=%s",
                            (Jsonb(receipt),time.time(),task['lease']))
            if row[1] == 'general_video' and (not revision or revision['final']):
                self.db.execute(f"UPDATE {SCHEMA}.rough_campaign_sources SET status='complete',reason=NULL,updated=%s WHERE profile=%s AND asset=%s",
                                (time.time(),self.profile,row[0]))
        return result

    def prepared(self, task: dict, parent_digest: str, chunks: list[dict], summary: dict) -> dict:
        """Admit server-validated scoped packets atomically with preparation finish."""
        from psycopg.types.json import Jsonb
        value = {'parent_digest':parent_digest, 'chunks':chunks, 'summary':summary}
        if not chunks or len({c['scope'] for c in chunks}) != len(chunks):
            raise ValueError('prepared_chunk_membership')
        content = digest(value)
        with self.db.transaction():
            prior = self.db.execute(f'''SELECT t.status,a.receipt FROM {SCHEMA}.rough_tasks t
                JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
                WHERE t.id=%s AND t.profile=%s AND t.lease=%s AND t.owner=%s FOR UPDATE OF t,a''',
                (task['id'],self.profile,task['lease'],task['owner'])).fetchone()
            if prior and prior[0] == 'complete':
                if prior[1].get('prepared_digest') != content:
                    raise ValueError('prepare_content_conflict')
                return prior[1]['preparation']
            row = self.owned(task,allow_held=True)
            if row[1] != 'general_prepare':
                raise ValueError('not_preparation')
            ids = [self.task(row[0],'general_chunk',c['scope'],c['payload']) for c in chunks]
            result = {**value,'child_ids':ids}
            receipt = {**row[6],'prepared_digest':content,'preparation':result}
            self.db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='complete',result_digest=%s,updated=%s WHERE id=%s",
                            (content,time.time(),task['id']))
            self.db.execute(f"UPDATE {SCHEMA}.rough_attempts SET status='complete',receipt=%s,updated=%s WHERE lease=%s",
                            (Jsonb(receipt),time.time(),task['lease']))
            self.db.execute(f"UPDATE {SCHEMA}.rough_campaign_sources SET status='running',updated=%s WHERE profile=%s AND asset=%s",
                            (time.time(),self.profile,row[0]))
        return result

    def latest_preparation(self, asset: str) -> dict | None:
        row = self.db.execute(f'''SELECT a.receipt,t.payload FROM {SCHEMA}.rough_tasks t
            JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease WHERE t.profile=%s AND t.asset=%s
            AND t.kind='general_prepare' AND t.status='complete'
            ORDER BY t.updated DESC,t.id DESC LIMIT 1''',(self.profile,asset)).fetchone()
        return row[0]['preparation'] if row and self.source_current(asset, row[1]) else None

    def terminal_children(self, asset: str, *, include_pending: bool = False) -> dict | None:
        """Return this video's exact declared members, including failed coverage."""
        with self.db.transaction():
            preparation = self.latest_preparation(asset)
            if preparation is None:
                return None
            children = self.db.execute(f'''SELECT id,payload->>'scope_id',status,result_digest,reason FROM {SCHEMA}.rough_tasks
                WHERE profile=%s AND asset=%s AND kind='general_chunk' AND id=ANY(%s) ORDER BY id''',
                (self.profile,asset,preparation['child_ids'])).fetchall()
            if {c[0] for c in children} != set(preparation['child_ids']):
                raise ValueError('join_child_membership')
            if not include_pending and any(c[2] not in TERMINAL for c in children):
                return None
            versions = self.db.execute(f'''SELECT source_version,source_sha256,binding_digest FROM
                {SCHEMA}.rough_campaign_sources WHERE profile=%s AND asset=%s''',(self.profile,asset)).fetchone()
            identity = dict(zip(('source_version','source_sha256','binding_digest'),versions)) | {'asset':asset}
            runs = ['general-'+tid for tid, _, status, _, _ in children if status == 'complete']
            results = self.db.execute(f'''SELECT k.run,k.chunk_id::text,r.result->'scope',r.receipt_sha256
                FROM {SCHEMA}.enrichment_result_keys k JOIN {SCHEMA}.model_results r USING(run,model,window_id)
                WHERE k.run=ANY(%s) AND k.model='linked_generic_v1' AND k.video_id=%s''',
                (runs, asset)).fetchall() if runs else []
            by_run = {r[0]: r[1:] for r in results}
            if set(by_run) != set(runs) or len(results) != len(runs):
                raise ValueError('join_missing_typed_result')
            output = []
            for tid,scope,status,sha,reason in children:
                if status not in TERMINAL:
                    status, sha, reason = 'pending', None, None
                child = {**identity,'task':tid,'scope':scope,'status':status,'result_digest':sha,'reason':reason}
                if status == 'complete':
                    run = 'general-' + tid
                    chunk_id, value, value_digest = by_run[run]
                    child.update(run=run, chunk_id=chunk_id, result=value, value_digest=value_digest)
                output.append(child)
            return {'preparation':preparation,'children':sorted(output,key=lambda c:c['scope'])}

    def terminal_summary_sources(self) -> list[str]:
        """Find idle terminal sources whose last chunk notification may have been lost."""
        rows = self.db.execute(f'''SELECT c.asset
            FROM {SCHEMA}.rough_campaign_sources c
            JOIN LATERAL (
                SELECT a.receipt->'preparation'->'child_ids' AS children
                FROM {SCHEMA}.rough_tasks t JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease
                WHERE t.profile=c.profile AND t.asset=c.asset AND t.kind='general_prepare'
                    AND t.status='complete'
                ORDER BY t.updated DESC,t.id DESC LIMIT 1
            ) prep ON true
            WHERE c.profile=%s AND c.status='running'
                AND NOT EXISTS (
                    SELECT 1 FROM jsonb_array_elements_text(prep.children) expected(id)
                    LEFT JOIN {SCHEMA}.rough_tasks child ON child.id=expected.id
                    WHERE child.status IS NULL OR child.status NOT IN ('complete','failed','withheld'))
                AND NOT EXISTS (
                    SELECT 1 FROM {SCHEMA}.rough_tasks t
                    WHERE t.profile=c.profile AND t.asset=c.asset AND t.kind='general_video'
                        AND (t.status IN ('pending','running','reconciliation_required')
                             OR (t.status IN ('failed','withheld')
                                 AND t.payload->'summary_revision'->>'final'='true')))
            ORDER BY c.updated,c.asset LIMIT 8''', (self.profile,)).fetchall()
        return [row[0] for row in rows]

    def lock_summary_source(self, asset: str) -> bool:
        """Serialize admissions for a single source using its existing campaign row."""
        row = self.db.execute(f'''SELECT status FROM {SCHEMA}.rough_campaign_sources
            WHERE profile=%s AND asset=%s FOR UPDATE''', (self.profile, asset)).fetchone()
        return row is not None and row[0] == 'running'

    def prior_summary(self, asset: str, preparation_id: str) -> tuple[bool, dict | None]:
        """Allow one revision in flight and recover the most recent committed draft."""
        row = self.db.execute(f'''SELECT t.status,t.id,r.result
            FROM {SCHEMA}.rough_tasks t
            LEFT JOIN {SCHEMA}.model_results r ON r.run='general-'||t.id
                AND r.model=%s AND r.window_id='video'
            WHERE t.profile=%s AND t.asset=%s AND t.kind='general_video' AND t.status<>'superseded'
                AND t.payload->>'summary_preparation_id'=%s
            ORDER BY t.queued DESC,t.id DESC LIMIT 1''',
            (DRAFT_MODELS['linked_generic_v1'], self.profile, asset, preparation_id)).fetchone()
        if row is None:
            return False, None
        status, task_id, value = row
        if status != 'complete' or value is None:
            return True, None
        return False, {'run': 'general-'+task_id, 'scope': value['scope'],
                       'revision': value['summary_revision']}

    def carry_summary(self, task: dict, payload: dict, *, model_calls: int) -> dict:
        """Build a new coverage receipt from the prior immutable typed summary."""
        revision = payload['summary_revision']
        previous_run = revision['previous_run']
        results = self.repository.read(previous_run)['results']
        by_model = {result['model']: result for result in results}
        whole = by_model[DRAFT_MODELS['linked_generic_v1']]
        if not whole['source_current'] or whole['video_id'] != payload['asset']:
            raise ValueError('previous_summary_not_current')
        rows = []
        for model, draft_model in DRAFT_MODELS.items():
            result = by_model[draft_model]
            contexts = self.db.execute(f'''SELECT context_id::text FROM {SCHEMA}.result_context
                WHERE run=%s AND model=%s AND window_id='video' ORDER BY context_id''',
                (previous_run, draft_model)).fetchall()
            rows.append({'model': model, 'window_id': 'video', 'chunk_id': None,
                         'scope_kind': 'video', 'value': result['raw_result'],
                         'contexts': [row[0] for row in contexts]})
        prepared = {'run': 'general-'+task['id'], 'video_id': payload['asset'],
                    'version_id': whole['version_id'], 'source_sha256': payload['source_sha256'],
                    'binding_digest': payload['binding_digest'], 'scope_id': 'video',
                    'input_digest': payload['input_digest'], 'parents': [], 'chunks': [],
                    'contexts': [], 'results': rows, 'schema': 'linked-enrichment-v1',
                    'scale': True, 'new_model_calls': model_calls}
        return prepared

    def expire(self) -> int:
        """An expired lease is unknown execution, never automatic reinference."""
        with self.db.transaction():
            return self.db.execute(f'''UPDATE {SCHEMA}.rough_tasks SET status='reconciliation_required',
                reason='lease_expired_execution_unknown',updated=%s
                WHERE profile=%s AND status='running' AND deadline<%s''',
                (time.time(),self.profile,time.time())).rowcount

    def report_error(self, task: dict, error_type: str, trace: dict) -> None:
        """Expose a failed worker step immediately without resetting its claim."""
        from psycopg.types.json import Jsonb
        with self.db.transaction():
            row=self.owned(task,allow_held=True)
            receipt={**row[6],'last_error':{'type':error_type,'observed':time.time(),'trace_context':trace}}
            self.db.execute(f'UPDATE {SCHEMA}.rough_attempts SET receipt=%s,updated=%s WHERE lease=%s',
                            (Jsonb(receipt),time.time(),task['lease']))
