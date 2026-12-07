"""Server-owned saved/native intake and publication for the general rough queue."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import time

from enrichment_repository import Repository, SCHEMA, digest, encoded
from enrichment_server import connect, load_saved
from general_scale_contract import bind_indexed_frames, scoped_input, prepare_result
from general_scale_queue import GeneralQueue
from general_summary_revision import INITIAL_DRAFT_FRAMES, REVIEW_CONTRACT_VERSION, attach_revision, impact_decision, plan_revision
from rollout_io import pin, seal


class Service:
    def __init__(self, db, config: dict, clock):
        self.db,self.config,self.clock=db,config,clock
        self.profile=config['profile']
        self.root=Path(config['state_root'])
        self.repo=Repository(db,clock.tracer)
        self.queue=GeneralQueue(db,self.profile,self.repo)

    def backfill_step(self, owner: str, claim_id: str) -> dict:
        """Use the existing SKIP LOCKED queue for one repeatable GPS intake stage."""
        task=self.queue.claim(owner,'general_backfill',claim_id,1200)
        if task is None:return {'status':'no_eligible_work'}
        if not task['current_attempt']:return {'status':'held','reason':'replaced_attempt'}
        if task['status']=='complete':return task['attempt_receipt']['backfill']
        try:
            if task['scope']=='identity-backfill':
                from identity_backfill import publish
                with self.db.transaction():
                    self.queue.owned(task)
                    result=publish(self.db,self.repo,task)
                    return self.queue.finish_backfill(task,result)
            context=self.location_preflight(task['asset'])
            if not context['eligible'] and context['availability']['recorded_location']=='read_error':
                raise ValueError('location_metadata_read_error')
            if context['eligible']:
                admission=self.refresh_native(task['asset'],self.profile)
                result={'asset':task['asset'],'status':'prepared',
                        'child_ids':admission['preparation']['child_ids']}
            else:
                result={'asset':task['asset'],'status':'skipped_no_saved_location'}
            return self.queue.finish_backfill(task,result)
        except Exception as exc:
            self.queue.report_error(task,type(exc).__name__,self.clock.carrier())
            raise

    def location_preflight(self, asset: str) -> dict:
        """Check existing context for an explicitly allowed backfill source."""
        if asset not in self.config.get('refresh_assets',[]):raise ValueError('explicit_refresh_asset_required')
        sys.path.append(str(Path(self.config['native_store']).parent))
        import rollout_store as native
        from general_native_packet import saved_context
        _,snapshot=native.native();jobs,_=snapshot();job=next(j for j in jobs if j['asset']==asset)
        with self.db.transaction():
            self.db.execute('SET TRANSACTION READ ONLY')
            expected=self.config.get('refresh_bindings',{}).get(asset)
            current=self.db.execute('SELECT n.source_version,b.binding_digest FROM household_video_index.partition_data n JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s',(asset,)).fetchone()
            if expected and list(current or ())!=expected:raise ValueError('backfill_source_changed')
            _,context,_=saved_context({**job,'samples':[]},self.db)
        return {'asset':asset,'availability':context['availability'],
                'eligible':bool(context['saved_locations'] or context['saved_gps_enrichment'])}

    def refresh_native(self, asset: str, request_id: str) -> dict:
        """Freeze one explicitly allowed refresh; retries retain its exact context."""
        if asset not in self.config.get('refresh_assets', []) or not request_id:
            raise ValueError('explicit_refresh_asset_required')
        authority=self.config['native_store']
        sys.path.append(str(Path(authority).parent))
        import rollout_store as native
        from general_native_packet import build
        path=self.root/'refreshes'/digest([asset,request_id])/'parent.json'
        lock=int(digest([self.profile,asset,request_id])[:15],16)
        if not self.db.execute('SELECT pg_try_advisory_lock(%s)',(lock,)).fetchone()[0]:
            raise ValueError('refresh_in_progress')
        try:
            expected=self.config.get('refresh_bindings',{}).get(asset)
            if expected:
                current=self.db.execute('SELECT n.source_version,b.binding_digest FROM household_video_index.partition_data n JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s',(asset,)).fetchone()
                if list(current or ())!=expected:raise ValueError('backfill_source_changed')
            if path.exists():
                parent=json.loads(path.read_bytes())
            else:
                _,snapshot=native.native();jobs,stages=snapshot()
                job=next(j for j in jobs if j['asset']==asset)
                with self.db.transaction():
                    self.db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                    spec=native.source_spec(job,stages.get((asset,job['source_version']),[]),self.profile,self.db)
                    parent=build(self.db,spec)
                seal(path,encoded(parent))
            return self.admit_parent(parent,None,None)
        finally:
            self.db.execute('SELECT pg_advisory_unlock(%s)',(lock,))

    def admit_saved(self, asset: str) -> dict:
        """Reuse a previously validated packet; recheck exact current DB ownership."""
        from psycopg.types.json import Jsonb
        from general_scale_views import render
        if asset not in self.config['saved_sources']:
            raise ValueError('source_not_in_finite_admission')
        saved=load_saved(self.db,self.config['saved_sources'][asset],'luna_generic_rough_v1','video-and-chunks')
        host=Path(saved['manifest']['host_root'])
        parent=json.loads((host/'input.json').read_bytes())
        if parent['asset']!=asset or any(saved['result'][k]!=parent[k] for k in
                ('asset','source_version','source_sha256','binding_digest')):
            raise ValueError('saved_input_owner')
        if pin(host/'manifest.json')!=saved['manifest']['manifest_sha256']:
            raise ValueError('saved_manifest_digest')
        expected=json.loads((host/'manifest.json').read_bytes())['files']['input.json']
        if pin(host/'input.json')!=expected:
            raise ValueError('saved_input_digest')
        return self.admit_parent(parent, host, self.config['saved_sources'][asset])

    def admit_native(self, asset: str | None, lane: int | None = None) -> dict | None:
        """Run legacy intake exclusively or one of two disjoint parallel lanes."""
        authority = self.config.get('native_store')
        if not authority:
            raise ValueError('native_intake_not_configured')
        if lane is not None and (type(lane) is not int or lane not in (0, 1)):
            raise ValueError('native_intake_lane')
        lock = int(digest([self.profile, 'native-intake'])[:15], 16)
        if lane is None:
            if not self.db.execute('SELECT pg_try_advisory_lock(%s)', (lock,)).fetchone()[0]:
                return None
            try:
                return self._admit_native(asset, authority)
            finally:
                self.db.execute('SELECT pg_advisory_unlock(%s)', (lock,))
        # The shared lock excludes earlier revisions' unpartitioned intake.
        if not self.db.execute('SELECT pg_try_advisory_lock_shared(%s)', (lock,)).fetchone()[0]:
            return None
        try:
            lane_lock = int(digest([self.profile, 'native-intake-lane', lane])[:15], 16)
            if not self.db.execute('SELECT pg_try_advisory_lock(%s)', (lane_lock,)).fetchone()[0]:
                return None
            try:
                return self._admit_native(asset, authority, lane)
            finally:
                self.db.execute('SELECT pg_advisory_unlock(%s)', (lane_lock,))
        finally:
            self.db.execute('SELECT pg_advisory_unlock_shared(%s)', (lock,))

    def _admit_native(self, asset: str | None, authority: str, lane: int | None = None) -> dict | None:
        """Admit a current source within the owned intake partition."""
        sys.path.append(str(Path(authority).parent))
        import rollout_store as native
        from general_native_packet import build
        _, snapshot = native.native()
        jobs, stages = snapshot()
        eligible = self.db.execute(f'''
            SELECT asset,source_version FROM {SCHEMA}.rough_campaign_sources
            WHERE profile=%s AND status='pending' AND reason='needs_native_preparation'
            AND (%s::text IS NULL OR asset=%s)''', (self.profile,asset,asset)).fetchall()
        versions = dict(eligible)
        candidates = [job for job in jobs if versions.get(job['asset']) == job['source_version']
                      and job['asset'] in versions
                      and (lane is None or int(digest(job['asset'])[-1], 16) % 2 == lane)]
        if not candidates:
            return None
        job = min(candidates, key=lambda row: (row.get('duration_ms') or 10**12, row['asset']))
        asset, version = job['asset'], job['source_version']
        try:
            with self.clock.span('Check source and gather saved context'):
                with self.db.transaction():
                    self.db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                    spec = native.source_spec(job, stages.get((asset,version), []), self.profile, self.db)
                    parent = build(self.db, spec)
            result = self.admit_parent(parent, None, None)
            return {**result, 'tracking': parent['tracking']}
        except (OSError, ValueError) as error:
            reason = str(error) if isinstance(error, ValueError) else type(error).__name__
            blocked = {'missing_manifest_custody','native_stage_binding','native_pg_binding_not_ready',
                       'native_payload_digest','source_digest','retained_frame_changed',
                       'retained_frame_geometry','FileNotFoundError'}
            if reason not in blocked:
                raise
            self.db.execute(f"""UPDATE {SCHEMA}.rough_campaign_sources
                SET status='blocked',reason=%s,updated=%s
                WHERE profile=%s AND asset=%s AND source_version=%s AND status='pending'""",
                (reason,time.time(),self.profile,asset,version))
            return {'asset':asset,'blocked':reason}

    def admit_parent(self, parent: dict, host: Path | None, saved_run: str | None) -> dict:
        """Create scoped tasks from server-validated native or saved evidence."""
        from general_scale_views import render

        asset = parent['asset']
        frame_root = str(host) if host is not None else None
        origin = 'previously validated source/context/pose/track packet' if saved_run else 'native retained evidence'
        with self.db.transaction():
            current=self.db.execute('SELECT p.source_version,b.binding_digest FROM household_video_index.partition_data p JOIN household_video_index.provenance_data b USING(asset) WHERE p.asset=%s',(asset,)).fetchone()
            if current!=(parent['source_sha256'],parent['binding_digest']):
                raise ValueError('source_changed')
            self.db.execute(f'''INSERT INTO {SCHEMA}.rough_campaign_sources VALUES(%s,%s,%s,%s,%s,'pending',NULL,%s)
                ON CONFLICT(profile,asset) DO NOTHING''',
                (self.profile,asset,parent['source_version'],*current,time.time()))
        root=self.root/'sources'/asset/digest(parent)
        seal(root/'parent.json',encoded(parent))
        # Keep the first actual admission's carrier across lost-reply retries.
        # Retry spans are new observations; they cannot change immutable work.
        carrier_path=root/'source-trace.json'
        if not carrier_path.exists():
            try:seal(carrier_path,encoded(self.clock.carrier()))
            except ValueError:
                if not carrier_path.exists():raise
        source_carrier=json.loads(carrier_path.read_bytes())
        base={k:parent[k] for k in ('asset','source_version','source_sha256','binding_digest')}
        payload={**base,'scope_id':'source','input_digest':digest(parent),'parent':str(root/'parent.json'),
                 'frame_root':frame_root,'saved_generic_run':saved_run}
        with self.db.transaction():
            tid=self.queue.task(asset,'general_prepare','source',payload)
        owner, key = ('Piglet-saved-input-adapter', 'saved-') if saved_run else ('Piglet-native-input-adapter', 'native-')
        claim=self.queue.claim(owner,'general_prepare',key+tid,300,task_id=tid)
        if claim is None or claim['id']!=tid:
            raise ValueError('saved_admission_claim_mismatch')
        if claim['status']=='complete':
            return {'asset':asset,'preparation':claim['attempt_receipt']['preparation'],
                    'reuse':origin,'new_extraction_calls':0}
        chunks=[]
        with self.clock.span('Prepare chunk evidence views'):
            for scope in parent['scopes']:
                if scope['id']=='video':continue
                inp=scoped_input(parent,scope['id'])
                remote_pages = saved_run is None and self.config.get('still_fawn_pages', False)
                with self.clock.span('Render exact clip views', worker_host='Still-Fawn' if remote_pages else 'Piglet'):
                    view=render(inp,host,root/'scopes'/digest(scope),remote_pages=remote_pages)
                chunks.append({'scope':scope['id'],'payload':{**view,'parent':payload['parent'],
                    'frame_root':frame_root,'trace_context':source_carrier}})
        summary = {'parent':payload['parent'], 'frame_root':frame_root}
        if self.config.get('incremental_summaries'):
            eligible = {index for scope in parent['scopes'] if scope['id'] != 'video'
                        for index in scope['frame_indices']}
            summary['draft_min_frames'] = min(INITIAL_DRAFT_FRAMES, len(eligible))
        result=self.queue.prepared(claim,digest(parent),chunks,summary)
        return {'asset':asset,'preparation':result,'reuse':origin,
                'new_extraction_calls':0}

    def join(self, asset: str, *, final_only: bool = False) -> dict | None:
        if self.config.get('incremental_summaries'):
            return self.join_incremental(asset, final_only=final_only)
        from general_scale_views import render
        joined=self.queue.terminal_children(asset)
        if joined is None:return None
        summary=joined['preparation']['summary']
        parent=json.loads(Path(summary['parent']).read_bytes())
        children=joined['children']
        inp=scoped_input(parent,'video',children)
        root=self.root/'summaries'/asset/digest(inp)
        with self.clock.span('Prepare video summary evidence'):
            frame_root = Path(summary['frame_root']) if summary['frame_root'] else None
            view=render(inp,frame_root,root)
        carrier_path=Path(summary['parent']).parent/'source-trace.json'
        payload={**view,'children':children,'parent':summary['parent'],'trace_context':json.loads(carrier_path.read_bytes())}
        with self.db.transaction():
            tid=self.queue.task(asset,'general_video','video',payload)
        return {'task':tid,'children':len(children),'input_digest':view['input_digest']}

    def summary_candidate(self, asset: str) -> dict | None:
        """Read exact chunk membership and the last draft under the campaign row lock."""
        if not self.queue.lock_summary_source(asset):
            return None
        joined = self.queue.terminal_children(asset, include_pending=True)
        if joined is None:
            return None
        prep = joined['preparation']
        preparation_id = digest([prep['parent_digest'], prep['child_ids']])
        blocked, previous = self.queue.prior_summary(asset, preparation_id)
        if blocked:
            return None
        revision = plan_revision(joined['children'], previous,
                                 minimum_frames=prep['summary'].get('draft_min_frames', INITIAL_DRAFT_FRAMES))
        if revision is None:
            return None
        return {**joined, 'preparation_id': preparation_id, 'revision': revision, 'previous': previous}

    def join_incremental(self, asset: str, *, final_only: bool = False) -> dict | None:
        """Seal a snapshot outside the lock, then enqueue only if it is still current."""
        from general_scale_views import render
        while True:
            with self.db.transaction():
                candidate = self.summary_candidate(asset)
            if candidate is None or (final_only and not candidate['revision']['final']):
                return None
            summary = candidate['preparation']['summary']
            parent = json.loads(Path(summary['parent']).read_bytes())
            children, revision = candidate['children'], candidate['revision']
            if digest(parent) != candidate['preparation']['parent_digest']:
                raise ValueError('summary_parent_digest')
            if revision['mode'] == 'carry':
                view = {key: parent[key] for key in ('asset', 'source_version', 'source_sha256', 'binding_digest')}
                view.update(scope_id='video', input_digest=digest([candidate['preparation_id'], revision]))
            else:
                inp = scoped_input(parent, 'video', children, incremental=True)
                inp['summary_revision'] = revision
                if revision['mode'] == 'review':
                    inp['review_contract_version'] = REVIEW_CONTRACT_VERSION
                    inp['previous_summary'] = candidate['previous']['scope']
                root = self.root/'summaries'/asset/digest(inp)
                frame_root = Path(summary['frame_root']) if summary['frame_root'] else None
                view = render(inp, frame_root, root)
            carrier_path = Path(summary['parent']).parent/'source-trace.json'
            payload = {**view, 'children': children, 'parent': summary['parent'],
                       'summary_preparation_id': candidate['preparation_id'], 'summary_revision': revision,
                       'trace_context': json.loads(carrier_path.read_bytes())}
            with self.db.transaction():
                current = self.summary_candidate(asset)
                if current != candidate:
                    if current is None:
                        return None
                    continue
                tid = self.queue.task(asset, 'general_video', 'video', payload)
            return {'task': tid, 'children': len(children), 'final': revision['final'],
                    'mode': revision['mode'], 'input_digest': view['input_digest']}

    def reconcile_summary(self) -> dict | None:
        """Recover a terminal join when no worker carried its last chunk notification."""
        if self.config.get('incremental_summaries'):
            for asset in self.queue.terminal_summary_sources():
                joined = self.join_incremental(asset, final_only=True)
                if joined:
                    return joined
        return None

    def finish_coverage(self, task: dict, host: str) -> dict:
        """Save unchanged prose with current coverage without starting a model."""
        with self.db.transaction():
            row = self.queue.owned(task, allow_held=True, allow_complete=True)
            revision = row[3].get('summary_revision')
            if not revision or revision['mode'] != 'carry':
                raise ValueError('coverage_revision_required')
            if row[4] == 'complete':
                return row[6]['publication']
            prepared = self.queue.carry_summary(task, row[3], model_calls=0)
            attach_revision(prepared, row[3]['children'], revision, impact_decision({}, revision))
            return self.queue.finish(task, prepared, row[3]['input_digest'], host=host)

    def ready_work(self) -> dict:
        """Read available work and count current leases for the intake buffer."""
        pending, active = self.db.execute(f'''
            SELECT count(*) FILTER (WHERE status='pending'),
                   count(DISTINCT owner) FILTER (WHERE status='running' AND deadline>%s)
            FROM {SCHEMA}.rough_tasks WHERE profile=%s
                AND kind IN ('general_chunk','general_video')
                AND status IN ('pending','running')''',(time.time(),self.profile)).fetchone()
        return {'pending':pending,'active_workers':active}

    def packet(self, task: dict) -> dict:
        """Only the current owned attempt receives its immutable server input."""
        with self.db.transaction():row=self.queue.owned(task,allow_held=True)
        root=Path(row[3]['root']);inp=json.loads((root/'input.json').read_bytes())
        if pin(root/'input.json')!=row[3]['input_digest']:raise ValueError('task_input_digest')
        names=['input.json','schema.json','prompt.txt','binding.py','render.py']+[i['file'] for i in inp['images']]
        from general_scale_views import request_identity
        return {'files':{n:base64.b64encode((root/n).read_bytes()).decode() for n in names},
                'input_digest':row[3]['input_digest'],'profile':self.profile,'provider_request_digest':digest(request_identity(root))}

    def provider_start(self, request: dict) -> dict:
        from general_scale_views import request_identity
        with self.db.transaction():
            row=self.queue.owned(request['task'])
            expected=digest(request_identity(Path(row[3]['root'])))
            if expected!=request['provider_request_digest']:
                raise ValueError('provider_packet_mismatch')
            return self.queue.provider_start(request['task'],expected,request['host'])

    def finish(self, request: dict) -> dict:
        task=request['task']
        # Replay is computed from the same immutable packet and raw answer; the
        # client cannot submit arbitrary relational owners or dependencies.
        row=self.db.execute(f'SELECT asset,payload FROM {SCHEMA}.rough_tasks WHERE id=%s AND profile=%s',
                            (task['id'],self.profile)).fetchone()
        if not row:raise ValueError('task_missing')
        inp=json.loads((Path(row[1]['root'])/'input.json').read_bytes())
        if pin(Path(row[1]['root'])/'input.json')!=row[1]['input_digest']:raise ValueError('task_input_digest')
        provider=request['provider']
        from general_scale_views import request_identity
        expected=request_identity(Path(row[1]['root']))
        executed=request['executed_request']
        if digest(expected)!=request['provider_request_digest'] or any(executed['files'].get(k)!=v for k,v in expected['files'].items()):
            raise ValueError('executed_request_files')
        if executed['model_requested']!=expected['model_requested']:
            raise ValueError('executed_model_request')
        command=executed['command']
        if command.count('model_reasoning_effort="high"')!=1 or command.count('-m')!=1 or command[command.index('-m')+1]!=expected['model_requested']:
            raise ValueError('executed_provider_profile')
        if executed['files'].get('provider_adapter.py')!=pin(Path(__file__).with_name('subscription_adapter.py')):
            raise ValueError('executed_provider_adapter')
        if provider['request_sha256']!=hashlib.sha256(request['executed_request_bytes'].encode()).hexdigest() or json.loads(request['executed_request_bytes'])!=executed:
            raise ValueError('provider_execution_request')
        for name in ('events','stderr'):
            if provider[name+'_sha256']!=hashlib.sha256(request[name+'_bytes'].encode()).hexdigest():
                raise ValueError('provider_output_binding')
        if provider['exit']!=0 or provider['answer_sha256']!=hashlib.sha256(request['answer_bytes'].encode()).hexdigest():
            raise ValueError('provider_answer_binding')
        answer=json.loads(request['answer_bytes'])
        import jsonschema
        jsonschema.validate(answer, json.loads((Path(row[1]['root'])/'schema.json').read_bytes()))
        evidence=self.root/'answers'/task['id']/digest(request)
        seal(evidence/'request.json',encoded(request))
        revision = row[1].get('summary_revision')
        impact = impact_decision(answer, revision) if revision else None
        if impact and impact['decision'] == 'already_covered':
            prepared = self.queue.carry_summary(task, row[1], model_calls=1)
            attach_revision(prepared, row[1]['children'], revision, impact)
            return self.queue.finish(task, prepared, request['provider_request_digest'])
        with self.clock.span('Bind description and decide extra details'):
            prepared=prepare_result('general-'+task['id'],inp,answer,self.config['policy'],provider,row[1].get('children'))
            samples = {p['sample']['id'] for p in inp['panels']}
            decision = self.root/'frame-index-links'/task['id']/'unindexed.json'
            if not decision.exists():
                found = self.db.execute('''
                    SELECT sample FROM household_video_index.frame_data
                    WHERE asset=%s AND sample=ANY(%s)
                ''', (row[0], sorted(samples))).fetchall()
                missing = sorted(samples - {r[0] for r in found})
                try:
                    seal(decision,encoded(missing))
                except ValueError:
                    if not decision.exists():
                        raise
            missing = set(json.loads(decision.read_bytes()))
            if not missing <= samples:
                raise ValueError('frame_index_decision_source')
            bind_indexed_frames(prepared, missing)
            if revision:
                attach_revision(prepared, row[1]['children'], revision, impact)
        with self.clock.span('Save chunk or video summary'):
            return self.queue.finish(task,prepared,request['provider_request_digest'])


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,required=True);args=parser.parse_args()
    config=json.loads(args.config.read_bytes())
    overlay=config['validator'];receipt=Path(overlay['root']).parent/'receipt.json'
    if pin(receipt)!=overlay['receipt_sha256']:raise ValueError('validator_runtime_receipt')
    for name,sha in json.loads(receipt.read_bytes())['files'].items():
        if pin(Path(overlay['root'])/name)!=sha:raise ValueError('validator_runtime_file')
    sys.path.insert(0,overlay['root'])
    from general_scale_telemetry import GeneralScaleTelemetry
    clock=GeneralScaleTelemetry(Path(config['state_root'])/'telemetry'/str(time.time_ns()),config['profile'],'Piglet','PostgreSQL / saved input views')
    with connect() as db:
        service=Service(db,config,clock)
        print(json.dumps({'ready':True,'pid':os.getpid(),'database_pid':db.info.backend_pid}),flush=True)
        for line in sys.stdin:
            request={}
            try:
                request=json.loads(line);op=request['op']
                with clock.span('General coordinator '+op,carrier=request.get('trace_context')) as span:
                    if op=='admit_saved':result=service.admit_saved(request['asset'])
                    elif op=='refresh_native':result=service.refresh_native(request['asset'],request['refresh_id'])
                    elif op=='location_preflight':result=service.location_preflight(request['asset'])
                    elif op=='backfill_step':result=service.backfill_step(request['owner'],request['claim_id'])
                    elif op=='admit_native':result=service.admit_native(request.get('asset'), request.get('lane'))
                    elif op=='ready_work':result=service.ready_work()
                    elif op=='claim':result=service.queue.claim(request['owner'],request['kind'],request['claim_id'],request['lease_seconds'],task_id=request.get('task_id'))
                    elif op=='packet':result=service.packet(request['task'])
                    elif op=='renew':result=service.queue.renew(request['task'],request['lease_seconds'])
                    elif op=='provider_start':result=service.provider_start(request)
                    elif op=='finish':result=service.finish(request)
                    elif op=='join':result=service.join(request['asset'],final_only=request.get('final_only',False))
                    elif op=='reconcile_summary':result=service.reconcile_summary()
                    elif op=='finish_coverage':result=service.finish_coverage(request['task'],request['host'])
                    elif op=='read':result=service.repo.read(request['operation_id'])
                    elif op=='expire':result=service.queue.expire()
                    elif op=='report_error':result=service.queue.report_error(request['task'],request['error_type'],request.get('trace_context',{}))
                    elif op=='flush_traces':result=clock.flush()
                    else:raise ValueError('unknown_general_operation')
                    trace=format(span.get_span_context().trace_id,'032x')
                print(json.dumps({'ok':True,'result':result,'request_id':request.get('request_id'),'trace_id':trace}),flush=True)
            except Exception as exc:
                diagnostics = getattr(exc, 'diag', None)
                print(json.dumps({'ok':False,'error':type(exc).__name__,
                    'reason':str(exc) if isinstance(exc,ValueError) else
                             getattr(diagnostics, 'constraint_name', None),
                    'request_id':request.get('request_id')}),flush=True)
        clock.flush()


if __name__=='__main__':main()
