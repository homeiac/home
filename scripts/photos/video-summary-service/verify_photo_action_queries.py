#!/usr/bin/env python3
"""Exercise saved-photo natural language, deterministic replay, counts and paging."""
import argparse
import json
import os
from pathlib import Path
import time
import urllib.request

QUERIES = {
    'matches': 'Find photos with named faces and actions explicitly linked to those individual face occurrences. Return counts of photos with faces, individually linked actions, and both; do not use scene captions or co-presence as action links.',
    'gaps': 'List potential photo backfill items where faces lack named identities or explicitly linked individual actions. Return counts by gap reason and a paginated candidate log. Do not enqueue or run backfill.',
}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='Optional private JSON receipt; never commit this data')
    args=parser.parse_args()
    base=os.environ.get('VIDEO_SUMMARY_URL','https://video-summary.app.home.panderosystems.com').rstrip('/')
    if not base.startswith('https://'):
        raise ValueError('HTTPS required')
    token=Path(os.environ['VIDEO_SUMMARY_TOKEN_FILE']).read_text().strip()
    def request(route,body):
        started=time.perf_counter()
        req=urllib.request.Request(base+route,data=json.dumps(body).encode(),
            headers={'Content-Type':'application/json','Authorization':'Bearer '+token})
        with urllib.request.urlopen(req,timeout=150) as response:
            result=json.load(response)
        result['client_seconds']=round(time.perf_counter()-started,4)
        return result
    receipt={}
    for mode,query in QUERIES.items():
        first=request('/v1/search',dict(query=query,limit=3))
        if first['status']!='supported' or first['provider']!='photo_actions' or first['params']['view']!=mode:
            raise ValueError('photo_query_compilation_failed')
        replay=dict(query_id=first['query_id'],revision=first['revision'],params=first['params'],limit=3)
        warm=request('/v1/query',replay)
        assert warm['execution_model_calls']=='none' and warm['queue_dispatch'] is False
        assert warm['counts']==first['counts']
        assert [r['asset'] for r in warm['results']]==[r['asset'] for r in first['results']]
        if mode=='matches':
            assert all(any(f['name'] and any(a['explicit'] for a in f['actions']) for f in r['faces']) for r in warm['results'])
        else:
            assert all(r['gaps'] for r in warm['results'])
        second=request('/v1/query',{**replay,'cursor':warm['next_cursor']}) if warm['next_cursor'] else None
        if second:
            assert not ({r['asset'] for r in warm['results']} & {r['asset'] for r in second['results']})
            assert second['counts']==warm['counts']
        receipt[mode]=dict(query=query,first=first,replay=warm,next_page=second)
        print(json.dumps(dict(view=mode,query_id=warm['query_id'],revision=warm['revision'],
            first_seconds=first['client_seconds'],replay_seconds=warm['client_seconds'],query_seconds=warm['query_seconds'],
            counts=warm['counts'],gap_counts=warm['gap_counts'],pagination_verified=bool(second),
            examples=[dict(asset=r['asset'],url=r['immich_url'],date=r['date'],gaps=r['gaps'],
                           people=[dict(name=f['name'],actions=sorted({a['verb'] for a in f['actions'] if a['explicit']})) for f in r['faces']])
                      for r in warm['results']]),ensure_ascii=False),flush=True)
    if args.output:
        # This is an explicit private deliverable, not a cache or credential copy.
        with args.output.open('x') as target:
            os.chmod(args.output,0o600)
            json.dump(receipt,target,ensure_ascii=False,indent=2)


if __name__=='__main__':
    main()
