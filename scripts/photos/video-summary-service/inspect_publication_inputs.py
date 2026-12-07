#!/usr/bin/env python3
"""Inspect input revision schema without printing private media or credentials."""
import os
from pathlib import Path
import subprocess
from provision_k8s import KUB

os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
code='''
import json
from video_summary_service.api import read_database
with read_database('8s') as db:
 rows=db.execute("SELECT column_name,data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='household_video_native_face_identity_current' ORDER BY ordinal_position").fetchall()
 print(json.dumps({'identity_revision_columns':rows}))
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
