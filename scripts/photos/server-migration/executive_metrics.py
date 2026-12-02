"""Piglet-local canonical video/index counts for the Knowledge Index summary.

Read-only SQL and existing coordinator journals only: no media reads, worker
probes, claims or service controls. Claims are never reported as model workers.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time

PREFIX = 'household_video_'
STATES = ('pending','running','blocked_source','complete','reused','failed','withheld_metadata')
INDEX_STATES = ('pending','indexed','held')


def queue_snapshot(path, now):
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        jobs=dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
        outbox=dict(db.execute('SELECT state,count(*) FROM temporal_index_outbox GROUP BY state'))
        claims=dict(db.execute("SELECT json_extract(request,'$.chunk_claim.backend'),count(*) FROM temporal_chunk_attempts WHERE state='active' GROUP BY 1"))
        # Original native acceptance time, with current version/stage/output binding.
        rows=db.execute("""SELECT j.asset,e.execution_backend,min(e.accepted_at)
          FROM jobs j JOIN temporal_execution e ON e.asset=j.asset AND e.source_version=j.source_version
          JOIN temporal_stages s ON s.asset=e.asset AND s.source_version=e.source_version
            AND s.stage=e.stage AND s.profile=e.profile AND s.reference=e.output_reference AND s.digest=e.output_sha256
          WHERE j.state='complete' AND e.stage='joints' AND e.output_reference=j.evidence_manifest GROUP BY j.asset,e.execution_backend""").fetchall()
    by_asset={}
    for asset,backend,accepted in rows:
        if asset in by_asset:raise ValueError('ambiguous_current_execution')
        by_asset[asset]=(backend,float(accepted))
    totals=Counter(b for b,_ in by_asset.values());rates=Counter(b for b,t in by_asset.values() if now-900<t<=now)
    unattributed=jobs.get('complete',0)-len(by_asset)
    if unattributed<0:raise ValueError('execution_scope_exceeds_completed')
    totals['legacy-unattributed']+=unattributed
    return {'jobs':jobs,'index':outbox,'claims':claims,'totals':dict(totals),'rates':dict(rates)}


def dispatch_snapshot(config, journal, progress, now):
    stamp=progress['observed']
    if not isinstance(stamp,(float,int)) or not 0<=now-stamp<=90:raise ValueError('stale_dispatch')
    disabled=set(config.get('disabled_backends',[]));counts={b:Counter() for b in config['backends']}
    for parent in journal['parents']:
        for child in parent['children']:
            if child.get('accepted') or child['state'] in ('released','no_interval','retained_native'):continue
            backend=child['backend']
            if backend not in counts:raise ValueError('unregistered_backend')
            counts[backend]['held' if child.get('hold') else 'outstanding']+=1
    return {b:{'observed':stamp,'held':v['held'],'outstanding':v['outstanding'],
               'state':3 if b in disabled else 2 if v['held'] else 1 if v['outstanding'] else 0}
            for b,v in counts.items()}


def render(snapshot, observed, dispatch=None, error=None):
    lines=[]
    def metric(name,value,**labels):
        suffix='{'+','.join(k+'='+json.dumps(str(v)) for k,v in sorted(labels.items()))+'}' if labels else ''
        lines.append(PREFIX+name+suffix+' '+str(value))
    metric('queue_available',int(snapshot is not None))
    if snapshot is not None:
        metric('observed_timestamp_seconds',observed)
        for state in set(STATES)|set(snapshot['jobs']):metric('jobs',snapshot['jobs'].get(state,0),state=state)
        for state in set(INDEX_STATES)|set(snapshot['index']):metric('index_entries',snapshot['index'].get(state,0),state=state)
        for backend in set(snapshot['claims'])|set(dispatch or {}):metric('active_chunk_claims',snapshot['claims'].get(backend,0),backend=backend)
        for backend,count in snapshot['totals'].items():
            metric('accepted_outputs',count,backend=backend)
            metric('accepted_outputs_per_second',snapshot['rates'].get(backend,0)/900,backend=backend,window_seconds=900)
    for backend,row in (dispatch or {}).items():
        metric('dispatch_observed_timestamp_seconds',row['observed'],backend=backend)
        metric('dispatch_state',row['state'],backend=backend)
        metric('dispatch_chunks',row['held'],backend=backend,kind='held')
        metric('dispatch_chunks',row['outstanding'],backend=backend,kind='outstanding')
    return '\n'.join(sorted(lines))+'\n'


def collect(root):
    config=json.loads((root/'provider-config.json').read_bytes())
    runtime=Path(json.loads((root/'relocation/source-closed.json').read_bytes())['runtime'])
    snapshot=None;error=None
    try:snapshot=queue_snapshot(runtime/'queue.sqlite3',time.time())
    except (OSError,ValueError,sqlite3.Error) as exc:error=type(exc).__name__+':'+str(exc)
    observed=time.time();dispatch={}
    for config_path,progress_path in ((root/'provider-config.json',root/'status.json'),(root/'mac-slave/config.json',root/'mac-slave/progress.json')):
        try:
            raw=config_path.read_bytes();cfg=json.loads(raw);journal=Path(cfg['root'])/'schedule/scheduler.json'
            state=json.loads(journal.read_bytes());progress=json.loads(progress_path.read_bytes())
            rows=dispatch_snapshot(cfg,state,progress,time.time())
            # Compare only assignment state; unrelated heartbeats do not invalidate it.
            again=dispatch_snapshot(cfg,json.loads(journal.read_bytes()),progress,time.time())
            if rows!=again or config_path.read_bytes()!=raw:raise ValueError('dispatch_changed_during_read')
            dispatch.update(rows)
        except (OSError,ValueError,KeyError):pass
    return render(snapshot,observed,dispatch,error),{'observed':observed,'queue_error':error,'dispatch_backends':len(dispatch)}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    text,receipt=collect(args.root);temporary=args.output.with_suffix('.tmp')
    with temporary.open('w') as stream:stream.write(text);stream.flush();os.fsync(stream.fileno())
    temporary.replace(args.output)
    print(json.dumps(receipt))
if __name__=='__main__':main()
