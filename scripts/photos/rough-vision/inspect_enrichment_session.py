"""Read the selected publisher's PostgreSQL wait state without query contents."""
import argparse
import json
from pathlib import Path
import sys
from rollout_io import seal
from rollout_contract import encoded
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

CODE = r'''
import json,pathlib,sys,time
p=json.load(sys.stdin);sys.path.insert(0,p['release']['root']);from enrichment_server import connect
with connect() as db:
 row=db.execute("SELECT pid,state,wait_event_type,wait_event,extract(epoch from clock_timestamp()-query_start)::float,pg_blocking_pids(pid) FROM pg_stat_activity WHERE pid=%s",(p['session']['database_pid'],)).fetchall()
 counts=db.execute("SELECT run FROM household_video_action_evaluation.enrichment_runs WHERE run LIKE 'linked-enrichment-%'").fetchall()
 path=pathlib.Path('/proc')/str(p['session']['pid'])/'status'
 state=[s for s in path.read_text().splitlines() if s.startswith(('Name:','State:','VmRSS:','Threads:'))] if path.exists() else ['absent']
 print(json.dumps({'observed':time.time(),'database':row,'process':state,'committed_operations':counts}))
'''
if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--release',type=Path,required=True);parser.add_argument('--session',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();value=remote('pumped-piglet',CODE,{'release':json.loads(a.release.read_bytes()),'session':json.loads(a.session.read_bytes())})
    seal(a.output,encoded(value));print(json.dumps(value))
