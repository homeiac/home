"""Verify actual committed stage queries and served Tempo spans for a finite outcome."""
import argparse,json,subprocess,time
from pathlib import Path
from rollout_io import seal,pin
from rollout_contract import encoded
from query_general import remote
from publish_enrichment_stages import READ
from read_general_trace import ident

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('outcome',type=Path);parser.add_argument('--config',type=Path,required=True);args=parser.parse_args()
    outcome=json.loads(args.outcome.read_bytes());config=json.loads(args.config.read_bytes());out=args.outcome.parent/'verification'/str(time.time_ns());rows=[]
    for item in outcome['items']:
        query=remote('pumped-piglet',READ,{**config,'run':item['publication']['run']})
        seal(out/(item['asset']+'-query.json'),encoded(query))
        trace=item['trace_id'];route='/api/v1/namespaces/monitoring/services/http:photo-tempo:3200/proxy/api/traces/'+trace
        result=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s','get','--raw',route],capture_output=True,text=True,check=True,timeout=30)
        raw=json.loads(result.stdout);unique={};count=0
        for batch in raw.get('batches',raw.get('resourceSpans',[])):
            for scope in batch.get('scopeSpans',batch.get('instrumentationLibrarySpans',[])):
                for span in scope['spans']:
                    count+=1;key=ident(span['spanId'])
                    if key in unique and unique[key]!=span:raise ValueError('conflicting_span_duplicate')
                    unique[key]=span
        expected={'Video enrichment: saved thin slice','generic.reuse_published_description','baseline.read_saved_frames_poses_tracks_clips',
                  'context.gather_existing_information','decision.choose_specific_enrichment','specific.reuse_or_skip',
                  'save.publish_stage_results','save.verify_exact_replay','query.read_committed_results'}
        if not expected<={s['name'] for s in unique.values()}:raise ValueError('missing_stage_spans')
        missing={ident(s.get('parentSpanId')) for s in unique.values() if s.get('parentSpanId')}-set(unique)
        if missing:raise ValueError('missing_parent_spans')
        roots=[s for s in unique.values() if s['name']=='Video enrichment: saved thin slice']
        if len(roots)!=1 or not any(ident(link['traceId'])==item['original_trace_id'] for link in roots[0].get('links',[])):raise ValueError('original_trace_link')
        seal(out/(trace+'.json'),encoded(raw))
        rows.append({'asset':item['asset'],'trace_id':trace,'unique_spans':len(unique),'raw_spans':count,
                     'stage_names':sorted({s['name'] for s in unique.values()}),'source_current':query['source_current'],
                     'publication_state':query['publication_state'],'generic_trace_link_verified':True,'tempo_sha256':pin(out/(trace+'.json'))})
    seal(out/'summary.json',encoded({'outcome_sha256':pin(args.outcome),'items':rows,'observed':time.time(),'rendered_verified':False}))
    print(json.dumps({'path':str(out/'summary.json'),'items':rows}))
