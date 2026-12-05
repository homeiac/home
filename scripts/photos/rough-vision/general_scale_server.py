"""Server-owned finite admission/claim/publication adapter for the general profile.

The first deployment admits only explicitly listed saved source packets. Broader
native intake is a separate operation; installing this adapter starts no campaign.
Uses the existing authenticated stdio route and PostgreSQL connection.
"""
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
from general_scale_contract import scoped_input, prepare_result
from general_scale_queue import GeneralQueue
from rollout_io import pin, seal


class Service:
    def __init__(self, db, config: dict, clock):
        self.db,self.config,self.clock=db,config,clock
        self.profile=config['profile']
        self.root=Path(config['state_root'])
        self.repo=Repository(db,clock.tracer)
        self.queue=GeneralQueue(db,self.profile,self.repo)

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
                 'frame_root':str(host),'saved_generic_run':self.config['saved_sources'][asset]}
        with self.db.transaction():
            tid=self.queue.task(asset,'general_prepare','source',payload)
        claim=self.queue.claim('Piglet-saved-input-adapter','general_prepare','saved-'+tid,300,task_id=tid)
        if claim is None or claim['id']!=tid:
            raise ValueError('saved_admission_claim_mismatch')
        if claim['status']=='complete':
            return {'asset':asset,'preparation':claim['attempt_receipt']['preparation'],
                    'reuse':'previously validated source/context/pose/track packet','new_extraction_calls':0}
        chunks=[]
        with self.clock.span('Prepare chunk evidence views'):
            for scope in parent['scopes']:
                if scope['id']=='video':continue
                inp=scoped_input(parent,scope['id'])
                view=render(inp,host,root/'scopes'/digest(scope))
                chunks.append({'scope':scope['id'],'payload':{**view,'parent':payload['parent'],
                    'frame_root':str(host),'trace_context':source_carrier}})
        result=self.queue.prepared(claim,digest(parent),chunks,{'parent':payload['parent'],'frame_root':str(host)})
        return {'asset':asset,'preparation':result,'reuse':'previously validated source/context/pose/track packet',
                'new_extraction_calls':0}

    def join(self, asset: str) -> dict | None:
        from general_scale_views import render
        joined=self.queue.terminal_children(asset)
        if joined is None:return None
        summary=joined['preparation']['summary']
        parent=json.loads(Path(summary['parent']).read_bytes())
        children=joined['children']
        inp=scoped_input(parent,'video',children)
        root=self.root/'summaries'/asset/digest(inp)
        with self.clock.span('Prepare video summary evidence'):
            view=render(inp,Path(summary['frame_root']),root)
        carrier_path=Path(summary['parent']).parent/'source-trace.json'
        payload={**view,'children':children,'parent':summary['parent'],'trace_context':json.loads(carrier_path.read_bytes())}
        with self.db.transaction():
            tid=self.queue.task(asset,'general_video','video',payload)
        return {'task':tid,'children':len(children),'input_digest':view['input_digest']}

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
        from general_contract import schema
        jsonschema.validate(answer,schema())
        evidence=self.root/'answers'/task['id']/digest(request)
        seal(evidence/'request.json',encoded(request))
        with self.clock.span('Bind description and decide extra details'):
            prepared=prepare_result('general-'+task['id'],inp,answer,self.config['policy'],provider,row[1].get('children'))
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
                    elif op=='claim':result=service.queue.claim(request['owner'],request['kind'],request['claim_id'],request['lease_seconds'])
                    elif op=='packet':result=service.packet(request['task'])
                    elif op=='renew':result=service.queue.renew(request['task'],request['lease_seconds'])
                    elif op=='provider_start':result=service.provider_start(request)
                    elif op=='finish':result=service.finish(request)
                    elif op=='join':result=service.join(request['asset'])
                    elif op=='read':result=service.repo.read(request['operation_id'])
                    elif op=='expire':result=service.queue.expire()
                    elif op=='report_error':result=service.queue.report_error(request['task'],request['error_type'],request.get('trace_context',{}))
                    elif op=='flush_traces':result=clock.flush()
                    else:raise ValueError('unknown_general_operation')
                    trace=format(span.get_span_context().trace_id,'032x')
                print(json.dumps({'ok':True,'result':result,'request_id':request.get('request_id'),'trace_id':trace}),flush=True)
            except Exception as exc:
                print(json.dumps({'ok':False,'error':type(exc).__name__,
                    'reason':str(exc) if isinstance(exc,ValueError) else None,'request_id':request.get('request_id')}),flush=True)
        clock.flush()


if __name__=='__main__':main()
