#!/usr/bin/env python3
"""Read progress and validity of saved-action lookup indexes; no private rows."""
import json
import os
from pathlib import Path
from provision_k8s import database


def main() -> None:
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    sql="""BEGIN READ ONLY;
    SELECT json_build_object('index',i.index_relid::regclass::text,'phase',phase,'blocks_done',blocks_done,'blocks_total',blocks_total,'lockers_done',lockers_done,'lockers_total',lockers_total,'waiting_for_pid',current_locker_pid)
    FROM pg_stat_progress_create_index i;
    SELECT json_build_object('index',c.relname,'valid',i.indisvalid,'ready',i.indisready,'bytes',pg_relation_size(c.oid))
    FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid WHERE c.relname LIKE 'summary_photo_%' OR c.relname LIKE 'summary_action_%';
    SELECT json_build_object('pid',pid,'state',state,'application',application_name,'role',usename,'transaction_seconds',extract(epoch FROM now()-xact_start),'query_kind',substring(ltrim(query) FROM '^[A-Za-z]+'),'wait_type',wait_event_type,'wait',wait_event,'photo_query',query LIKE '%photo_action_queries%')
    FROM pg_stat_activity WHERE backend_xmin IS NOT NULL AND xact_start<now()-interval '5 minutes';
    ROLLBACK;"""
    for target in [('immich-pilot','deploy/immich-postgres','immich','immich'),('database','postgres-postgresql-0','postgres','photo_enrichment')]:
        for line in database(*target,sql).splitlines():print(json.dumps(dict(database=target[-1],**json.loads(line))))


if __name__=='__main__':main()
