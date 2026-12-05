"""Read-only finite-slice metrics from committed stage results; no queue mutation."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

# Grafana abbreviates long node titles even when the graph panel has room.
# Keep the full stage names in saved evidence; use short, readable view labels.
DISPLAY_TITLES = {
    'source': 'Verify source match',
    'frames': 'Read saved frame data',
    'actions': 'MMAction2 actions',
    'context': 'Gather existing context',
    'decision': 'Choose extra detail',
    'save': 'Save results',
}

def json_equal(left,right):
    if type(left) in (int,float) and type(right) in (int,float):return left==right
    if type(left) is not type(right):return False
    if isinstance(left,dict):return left.keys()==right.keys() and all(json_equal(left[k],right[k]) for k in left)
    if isinstance(left,list):return len(left)==len(right) and all(json_equal(a,b) for a,b in zip(left,right))
    return left==right

def collect(selection: dict, store) -> str:
    now=time.time();lines=[];done=0;withheld=0;latest=0.;database,_=store.native()
    def emit(name,value,**labels):
        labels={"scope":"general-stages-four-videos",**labels}
        pairs=','.join(f'{k}={json.dumps(str(v))}' for k,v in sorted(labels.items()))
        lines.append(f'household_general_thin_{name}{{{pairs}}} {value}')
    with database() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        for case,item in enumerate(selection['items'],1):
            row=db.execute("SELECT r.result,r.receipt_sha256,m.manifest FROM household_video_action_evaluation.model_results r JOIN household_video_action_evaluation.model_runs m USING(run) WHERE r.run=%s AND r.model='general_context_decision_specific_v1' AND r.window_id='video-and-clips'",(item['run'],)).fetchone()
            if row is None:
                withheld+=1;continue
            value,sha,meta=row;root=Path(meta['host_root']);raw=(root/'host-validated.json').read_bytes()
            if hashlib.sha256(raw).hexdigest()!=sha or sha!=item['projection_sha256']:raise ValueError('stage_metrics_receipt')
            # Immutable bytes are authority for display; query row supplies native existence.
            original=json.loads(raw)
            if not json_equal(original,value) or meta['projection_sha256']!=sha:raise ValueError('stage_metrics_pg_value')
            value=original
            current=db.execute('SELECT n.source_version,b.binding_digest FROM household_video_index.partitions n JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s',(value['asset'],)).fetchone()
            valid=current==(value['source_sha256'],value['binding_digest'])
            done+=int(valid);withheld+=int(not valid);latest=max(latest,item['published_at'])
            case_id='case-'+str(case);states={s['id']:s['state'] for s in value['stages']};states['save']='completed' if valid else 'source changed'
            # Correct historical display semantics without rewriting immutable results.
            # The source fence above runs now; the committed run read its saved input
            # frame data. Neither status claims a new source decode or image read.
            states.update(source='verified',frames='completed')
            for index,node in enumerate(selection['nodes']):
                ident,title=node;rownum=index//2;column=index%2 if rownum%2==0 else 1-index%2
                state=states[ident] if valid else 'source changed'
                emit('node',1,case=case_id,trace_id=item['trace_id'],id=ident,title=DISPLAY_TITLES.get(ident,title),
                     subtitle=state,fixedX=column*230-115,fixedY=rownum*110-275,nodeRadius=18)
            for source,target in selection['edges']:
                emit('edge',1,case=case_id,id=source+'-'+target,source=source,target=target,
                     detail__basis='Logical dependency. Saved stages are reused; inspect trace for newly performed work.')
            emit('sets',len(value['decisions']),case=case_id)
            emit('specialist_sets_reused',len(value['specific_enrichment']),case=case_id)
    emit('scope',len(selection['items']));emit('sources',done,state='complete');emit('sources',withheld,state='withheld')
    emit('sources',0,state='pending');emit('observed_timestamp_seconds',now)
    emit('last_progress_timestamp_seconds',latest);emit('results',done,backend='saved-results/daft')
    # Closed finite evaluation: no ongoing production throughput or drain estimate.
    emit('results_per_minute',0,backend='saved-results/daft');emit('active_tasks',0)
    return '\n'.join(lines)+'\n'

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--selection',required=True,type=Path);parser.add_argument('--server-code',required=True,type=Path);parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args();sys.path.insert(0,str(args.server_code));import rollout_store
    text=collect(json.loads(args.selection.read_bytes()),rollout_store)
    tmp=args.output.with_suffix('.partial');tmp.write_text(text);tmp.chmod(0o644);tmp.replace(args.output)
