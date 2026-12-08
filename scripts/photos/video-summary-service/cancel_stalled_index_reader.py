#!/usr/bin/env python3
"""Cancel an explicitly authorized stalled Immich SELECT, never a pod or writer.

Require its PID, old read-only transaction, application and ClientRead state.
Recheck backend start, query start and query digest before signaling, so a reused
PID or a connection that advances cannot be interrupted by stale approval.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import time
from provision_k8s import database

TARGET=('immich-pilot','deploy/immich-postgres','immich','immich')


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pid',type=int,required=True)
    parser.add_argument('--execute',action='store_true',help='Requires explicit user authorization for this read')
    parser.add_argument('--disconnect-if-needed',action='store_true',help='Disconnect only the same read-only session if cancellation does not release its snapshot')
    args=parser.parse_args()
    if args.pid<1:parser.error('positive PID required')
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    predicate=f"pid={args.pid} AND usename='immich' AND application_name='postgres.js' AND state='active' AND wait_event='ClientRead' AND backend_xid IS NULL AND backend_xmin IS NOT NULL AND query~*'^\\s*select' AND xact_start<now()-interval '50 minutes'"
    raw=database(*TARGET,"SELECT json_build_object('backend',backend_start::text,'query',query_start::text,'digest',md5(query)) FROM pg_stat_activity WHERE "+predicate).strip()
    if not raw:raise ValueError('authorized_stalled_read_no_longer_matches')
    identity=json.loads(raw)
    if not args.execute:
        print(json.dumps(dict(eligible=True,pid=args.pid,read_only=True)));return
    literal=lambda value:"convert_from(decode('"+base64.b64encode(value.encode()).decode()+"','base64'),'UTF8')"
    exact=predicate+" AND backend_start::text="+literal(identity['backend'])+" AND query_start::text="+literal(identity['query'])+" AND md5(query)="+literal(identity['digest'])
    result=database(*TARGET,'SELECT pg_cancel_backend(pid) FROM pg_stat_activity WHERE '+exact).strip()
    if result!='t':raise ValueError('read_changed_before_cancel')
    for _ in range(10):
        time.sleep(1)
        remaining=database(*TARGET,'SELECT count(*) FROM pg_stat_activity WHERE '+exact).strip()
        if remaining=='0':
            print(json.dumps(dict(cancelled=True,snapshot_released=True,pid=args.pid)));return
    if not args.disconnect_if_needed:raise RuntimeError('cancel_requested_but_snapshot_retained')
    result=database(*TARGET,'SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE '+exact).strip()
    if result!='t':raise ValueError('read_changed_before_disconnect')
    print(json.dumps(dict(cancelled=True,disconnected_same_read_only_session=True,pid=args.pid)))


if __name__=='__main__':main()
