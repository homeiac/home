"""Explicit finite acceptance: fresh DB queries and exact served trace readback.

This script is a test, never a mandatory step after a normal publication.
"""
import argparse
import json
from pathlib import Path
import subprocess
import time
from enrichment_client import Client
from enrichment_repository import encoded
from rollout_io import seal,pin
from read_general_trace import ident


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument('outcome',type=Path)
    parser.add_argument('--config',type=Path,required=True);parser.add_argument('--release',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    outcome=json.loads(args.outcome.read_bytes());rows=[]
    with Client(json.loads(args.config.read_bytes()),json.loads(args.release.read_bytes())) as client:
        for item in outcome['items']:
            video=item.get('video_id',item.get('asset'));receipt=item.get('receipt',item.get('publication'))
            response=client.call('read',operation_id=receipt['run']);query=response['result']
            if len(query['results'])!=receipt['results']:raise ValueError('result_count')
            if any(r['video_id']!=video or r['source_current'] is not True for r in query['results']):raise ValueError('query_owner_or_current')
            generic=[r for r in query['results'] if r['model']=='linked_generic_v1'];masks=0
            for row in generic:
                for annotation in row['raw_result']['review_annotations']:
                    actor=next(a for a in row['usable_result']['scope']['actors'] if a['track']==annotation['track'])
                    if actor[annotation['field']]['usable_confidence'] is not None:raise ValueError('review_mask')
                    masks+=1
            seal(args.output/(video+'-query.json'),encoded(response))
            route='/api/v1/namespaces/monitoring/services/http:photo-tempo:3200/proxy/api/traces/'+item['trace_id']
            result=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s','get','--raw',route],text=True,capture_output=True,timeout=30)
            if result.returncode:
                seal(args.output/('trace-error-'+str(time.time_ns())+'.json'),encoded({'trace_id':item['trace_id'],'exit':result.returncode,'stderr':result.stderr}))
                raise RuntimeError('trace_readback_failed: '+result.stderr.strip()[:500])
            raw=json.loads(result.stdout);spans={}
            for group in raw.get('batches',raw.get('resourceSpans',[])):
                for scope in group.get('scopeSpans',group.get('instrumentationLibrarySpans',[])):
                    for span in scope['spans']:
                        key=ident(span['spanId'])
                        if key in spans and spans[key]!=span:raise ValueError('conflicting_trace_duplicate')
                        spans[key]=span
            names={s['name'] for s in spans.values()}
            if not {'Save enrichment','Prepare video and chunk links','database.transaction_and_commit'}<=names:raise ValueError('save_trace_missing')
            if {'save.verify_exact_replay','save.remote_validation_commit_readback'} & names:raise ValueError('obsolete_publish_path')
            missing={ident(s['parentSpanId']) for s in spans.values() if s.get('parentSpanId')}-set(spans)
            if missing:raise ValueError('missing_parent')
            seal(args.output/(item['trace_id']+'.json'),encoded(raw))
            rows.append({'video_id':video,'run':receipt['run'],'results':len(query['results']),
                         'chunks':sum(r['chunk_id'] is not None for r in generic),'review_masks':masks,
                         'native_face_candidates':len(generic[0]['raw_result']['shared']['native_face_links']),
                         'query_sha256':pin(args.output/(video+'-query.json')),
                         'trace_id':item['trace_id'],'trace_sha256':pin(args.output/(item['trace_id']+'.json')),
                         'trace_names':sorted(names),'unique_spans':len(spans)})
        seal(args.output/'delivery.json',encoded(client.call('flush_traces')))
    seal(args.output/'summary.json',encoded({'outcome_sha256':pin(args.outcome),'items':rows,'observed':time.time(),
                                          'rendered_verified':False,'scale':False,'new_model_calls':0}))
    print(json.dumps({'summary':str(args.output/'summary.json'),'items':rows}))


if __name__=='__main__':main()
