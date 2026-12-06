#!/usr/bin/env python3
"""Inspect receipt discovery plans and blocking state without media data."""
import os
from pathlib import Path
from provision_k8s import database
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
sql="""BEGIN READ ONLY; SET LOCAL statement_timeout='10s';
SELECT json_build_object('publisher_state',state,'wait_type',wait_event_type,'wait_event',wait_event,
 'elapsed_seconds',extract(epoch FROM now()-query_start)) FROM pg_stat_activity WHERE usename='video_summary_publisher';
EXPLAIN SELECT DISTINCT payload->>'parent',payload->>'input_digest'
FROM household_video_action_evaluation.rough_tasks
WHERE kind='general_prepare' AND status='complete'
AND payload->>'parent' IS NOT NULL AND payload->>'input_digest' IS NOT NULL;
SELECT indexdef FROM pg_indexes WHERE schemaname='household_video_action_evaluation' AND tablename='rough_tasks';
ROLLBACK;"""
print(database('database','postgres-postgresql-0','postgres','photo_enrichment',sql))
