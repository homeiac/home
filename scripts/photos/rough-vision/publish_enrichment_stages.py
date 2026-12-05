"""Publish typed video/chunk results through the persistent server repository."""
import json
from pathlib import Path
from enrichment_repository import digest, encoded
from rollout_io import seal

READ = r'''
import hashlib,json,pathlib,sys,time
p=json.load(sys.stdin);sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store
database,_=rollout_store.native()
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 row=db.execute("SELECT r.result,r.receipt_sha256,m.manifest FROM household_video_action_evaluation.model_results r JOIN household_video_action_evaluation.model_runs m USING(run) WHERE r.run=%s AND r.model='general_context_decision_specific_v1' AND r.window_id='video-and-clips'",(p['run'],)).fetchone()
 if row is None:raise ValueError('stage_run_missing')
 value,sha,meta=row;root=pathlib.Path(meta['host_root'])
 if meta['projection_sha256']!=sha:raise ValueError('stage_receipt_identity')
 current=db.execute('SELECT n.source_version,b.binding_digest FROM household_video_index.partitions n JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s',(value['asset'],)).fetchone()
 if current!=(value['source_sha256'],value['binding_digest']):raise ValueError('stage_source_changed')
 print(json.dumps({'observed':time.time(),'run':p['run'],'source_current':True,'result':value,'receipt_sha256':sha,'host_root':str(root),
  'publication_state':'saved','stage_state_overrides':{'source':'verified','frames':'completed','save':'completed'},
  'state_basis':'Fresh source-version/evidence match and committed receipt verification. The saved run read recorded frame data; no new source decode or image read is claimed.'}))
'''

def publish(root: Path, config: dict, clock, client) -> dict:
    """Prepare once, send once, return after the constrained transaction commits."""
    from opentelemetry import propagate
    request=json.loads((root/'stage-request.json').read_bytes())
    value=json.loads((root/'projection.json').read_bytes())
    identity={'video_id':value['asset'],'generic_run':request['generic_run'],
              'candidate_digest':digest(value)}
    operation='linked-enrichment-'+digest(identity)
    # Retain the stable operation before sending, including on a lost reply.
    seal(root/'publication-operation.json',encoded({'operation_id':operation,**identity}))
    carrier={};propagate.inject(carrier)
    with clock.span('save.database_request'):
        response=client.call('save_saved',operation_id=operation,video_id=value['asset'],
                             generic_run=request['generic_run'],candidate_stage=value,
                             trace_context=carrier)
    seal(root/'server-publication.json',encoded(response))
    seal(root/'server-receipt.json',encoded(response['result']))
    return response['result']
