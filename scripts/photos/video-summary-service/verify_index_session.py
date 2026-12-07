#!/usr/bin/env python3
"""Verify native session-lock contention and release without DDL or data writes."""
import json
import os
from pathlib import Path
from provision_k8s import KUB
from provision_read_indexes import PsqlSession

os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
command=KUB+['exec','-i','-n','database','postgres-postgresql-0','--','psql','-XqAt','-v','ON_ERROR_STOP=1','-U','postgres','-d','photo_enrichment']
one=PsqlSession(command);two=PsqlSession(command)
probe="SELECT json_build_object('locked',pg_try_advisory_lock(1359027910,510),'pid',pg_backend_pid());"
try:
    first=one.execute(probe)[0]
    if not first['locked']:raise ValueError('operator_running_do_not_probe')
    second=two.execute(probe)[0]
    same=one.execute("SELECT json_build_object('pid',pg_backend_pid());")[0]['pid']==first['pid']
finally:one.close()
try:
    released=two.execute(probe)[0]['locked']
    passed=same and first['pid']!=second['pid'] and not second['locked'] and released
    print(json.dumps({'passed':passed,'same_session':same,'competing_operator_refused':not second['locked'],'released_on_close':released}))
    if not passed:raise ValueError('session_lock_check_failed')
finally:two.close()
