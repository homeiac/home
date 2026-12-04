"""Actual committed replay and source-current PG readback, without model work."""
import argparse
import json
from pathlib import Path
import sys
import time
from rollout_io import seal,pin
from rollout_contract import encoded
from rollout_worker import bridge
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''
import json,pathlib,sys,time
p=json.load(sys.stdin);sys.path.insert(0,str(pathlib.Path(p['server_script']).parent));import rollout_store as s
database,_=s.native()
with database() as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 row=db.execute(f'SELECT digest,host_root,evidence FROM {s.SCHEMA}.current_rough_campaign_outputs WHERE task=%s',(p['task'],)).fetchone()
 if not row:raise ValueError('no_current_output')
 host=json.loads((pathlib.Path(row[1])/'validated.json').read_bytes())
 if host!=row[2]:raise ValueError('host_pg_evidence_mismatch')
 print(json.dumps({'digest':row[0],'root':row[1],'evidence':row[2],'source_current':True,'host_pg_equal':True,'observed':time.time()}))
'''
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--attempt',type=Path,required=True);a=p.parse_args();config=json.loads(a.config.read_bytes());root=a.attempt
 t=json.loads((root/'task.json').read_bytes());manifest=json.loads((root/'publication-manifest.json').read_bytes());key={'task':t['id'],'lease':t['lease'],'owner':t['owner']}
 prior=json.loads((root/'server-receipt.json').read_bytes());replay=bridge(config,op='finish',manifest=manifest,**key)
 if replay['digest']!=prior['digest'] or not replay.get('replayed'):raise ValueError('committed_replay_failed')
 changed={**manifest,next(iter(manifest)):'0'*64}
 try:bridge(config,op='finish',manifest=changed,**key)
 except RuntimeError as exc:
  if 'replay_manifest_changed' not in str(exc):raise
 else:raise ValueError('changed_replay_accepted')
 actual=remote('pumped-piglet',READ,{'server_script':config['server_script'],'task':t['id']})
 if actual['digest']!=prior['digest']:raise ValueError('fresh_readback_digest')
 dest=root/'verification'/str(time.time_ns());seal(dest/'pg-readback.json',encoded(actual))
 summary={'task':t['id'],'digest':prior['digest'],'exact_committed_replay':True,'changed_manifest_rejected':True,'fresh_current_pg_host_equal':True,'readback_sha256':pin(dest/'pg-readback.json'),'observed':time.time()}
 seal(dest/'summary.json',encoded(summary));print(json.dumps(summary))
