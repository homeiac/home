"""Compare equal windows of unique durable progress before changing Grafana.

This measures the same fixed manifest/profile. Sequential windows may contain
different video lengths or GPS eligibility; report both saved outputs and resolved
candidates, never count retries, chunk totals, or busy workers as video speedup.
"""
import argparse
import inspect
import json
from pathlib import Path

from enrichment_client import remote
from enrichment_repository import encoded
from monitor_video_backfill import read_receipts,receipt_snapshot,read_tasks,read_preflights,merge_preflights
from rollout_io import seal

def program() -> str:
    imports='import inspect,json,subprocess,sys,time\nfrom pathlib import Path\nfrom collections import Counter\n'
    funcs='\n'.join(inspect.getsource(f) for f in (receipt_snapshot,read_receipts,read_tasks,read_preflights,merge_preflights))
    funcs=funcs.replace('inspect.getsource(receipt_snapshot)',repr(inspect.getsource(receipt_snapshot)))
    return imports+funcs+r'''
p=json.load(sys.stdin);sys.path.insert(0,p['release']['root'])
from enrichment_server import connect
from enrichment_repository import SCHEMA,digest
receipts=read_receipts(p)
with connect() as db:
 tasks=read_tasks(db,p['profile']);preflights=read_preflights(db,p['profile'])
end=time.time();start=end-p['window'];merge_preflights(receipts,preflights,end)
saved={};resolved={}
for r in tasks:
 if r[2]=='complete' and r[6] and r[7]:
  saved[(r[0],r[1],r[8])]=r
  if r[1]=='general_video':resolved[r[0]]=r[4]
for asset,state in receipts['descriptions'].items():
 if state=='skipped_no_saved_location' and asset not in resolved:
  resolved[asset]=receipts['resolved_at'][asset]
outputs={kind:[digest(key) for key,r in saved.items() if r[1]==kind and start<r[4]<=end]
 for kind in ('general_video','general_chunk')}
outputs['resolved_candidates']=[digest(asset) for asset,t in resolved.items() if start<t<=end]
counts={k:len(v) for k,v in outputs.items()}
print(json.dumps({'profile':p['profile'],'window_seconds':p['window'],'start':start,'end':end,
 'counts':counts,'per_minute':{k:v*60/p['window'] for k,v in counts.items()},'unique_outputs':outputs}))
'''

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deployment',type=Path,required=True)
    parser.add_argument('--release',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--window',type=int,default=300)
    parser.add_argument('--baseline',type=Path)
    parser.add_argument('--after-activation',type=Path)
    args=parser.parse_args();plan=json.loads((args.deployment/'worker-plan.json').read_bytes())
    if args.window<=0:parser.error('positive measurement window required')
    packet={'profile':plan['profile'],'output':plan['output'],'manifest':plan['backfill_manifest'],
            'release':json.loads(args.release.read_bytes()),'window':args.window}
    result=remote('pumped-piglet',program(),packet)
    if args.baseline:
        baseline=json.loads(args.baseline.read_bytes())
        if baseline['profile']!=result['profile'] or baseline['window_seconds']!=args.window:
            raise ValueError('comparable_scope_and_window_required')
        cutoff=json.loads(args.after_activation.read_bytes())['observed'] if args.after_activation else baseline['end']
        if result['start']<cutoff:raise ValueError('full_post_activation_window_not_yet_available')
        if any(set(baseline['unique_outputs'][k]) & set(result['unique_outputs'][k]) for k in result['unique_outputs']):
            raise ValueError('replayed_output_in_speed_comparison')
        result['comparison']={k:{'baseline_per_minute':baseline['per_minute'][k],
            'fleet_per_minute':result['per_minute'][k],
            'ratio':result['counts'][k]/baseline['counts'][k] if baseline['counts'][k] else None}
            for k in result['counts']}
        result['speed_increased']=(result['counts']['resolved_candidates']>baseline['counts']['resolved_candidates']
                                  and result['counts']['general_video']>baseline['counts']['general_video'])
        result['caveat']='Equal-duration sequential windows; video complexity and GPS eligibility mix may differ.'
    seal(args.output,encoded(result))
    print(json.dumps({k:v for k,v in result.items() if k!='unique_outputs'}))
    if args.baseline and not result['speed_increased']:raise SystemExit('speedup not yet demonstrated; preserve this comparison')
