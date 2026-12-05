"""Verify the checkout's native location adapter on one saved video, read-only.

Runs these local modules in memory on Piglet: no install, inference or index writes.
Prints only availability, place labels and context counts; no private paths or ASR.
"""
import argparse
import json
from pathlib import Path
import subprocess
from uuid import UUID
from query_video_example import BOOT, remote

MODULES=('rollout_contract','rollout_io','general_contract','general_location_context','general_native_packet')
READ=BOOT+r'''
import types
for name,source in p['modules']:
 module=types.ModuleType(name);sys.modules[name]=module
 exec(compile(source,name+'.py','exec'),module.__dict__)
from source_inputs import native_snapshot
from general_native_packet import saved_context
jobs,_=native_snapshot();job=next(j for j in jobs if j['asset']==p['asset'])
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 db.execute("SET LOCAL statement_timeout='10s'")
 _,context,_=saved_context({**job,'samples':[]},db)
print(json.dumps({'coverage_videos':1,'asset':p['asset'],'availability':context['availability'],
 'places':[r.get('place') for r in context['saved_locations'] if r.get('place')],
 'recorded_locations':len(context['saved_locations']),
 'gps_enrichment_sources':[r['source'] for r in context['saved_gps_enrichment']],
 'nearby_candidate_count':sum(len(r.get('nearby_candidates',[])) for r in context['saved_gps_enrichment']),
 'new_location_provider_calls':context['new_location_provider_calls']}))
'''

def main() -> None:
    """Read and verify the exact local adapter without changing the runtime."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset',required=True,type=lambda value:str(UUID(value)))
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    packet={'asset':args.asset,'modules':[(name,(root/(name+'.py')).read_text()) for name in MODULES]}
    print(json.dumps(remote('pumped-piglet',READ,packet),indent=2))

if __name__=='__main__':
    try:main()
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'Remote location read failed')[-1400:]) from None
