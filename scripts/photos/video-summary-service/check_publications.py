#!/usr/bin/env python3
"""Report native publication progress and aggregate coverage without media IDs."""
import json
import os
from pathlib import Path
import subprocess
from provision_k8s import KUB

os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
pods=json.loads(subprocess.check_output(KUB+['get','pods','-n','video-summary','-l','app=video-summary-publisher','-o','json']))['items']
print(json.dumps({'publisher_pods':[{'name':p['metadata']['name'],'phase':p['status']['phase'],
    'node':p['spec'].get('nodeName'),
    'resources':{c['name']:c.get('resources') for c in p['spec']['containers']},
    'reason':p['status'].get('reason'), 'message':p['status'].get('message'),
    'containers':[{'name':c['name'],'state':c.get('state'), 'last_state':c.get('lastState'),
        'restarts':c.get('restartCount')} for c in p['status'].get('containerStatuses',[])],
    'images':[c['image'] for c in p['spec']['containers']]} for p in pods]},indent=2),flush=True)
code=r'''
import json
from video_summary_service.api import read_database
with read_database('8s') as db:
 counts=db.execute('SELECT composer_version,count(*),count(DISTINCT asset),max(published_at)::text FROM video_summary_publications.revisions GROUP BY composer_version').fetchall()
 reports=[r[0] for r in db.execute('SELECT report FROM video_summary_publications.runs ORDER BY recorded_at DESC LIMIT 3')]
 print(json.dumps({'published_revisions':counts,'recent_runs':reports},indent=2))
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
for pod in pods:
    if pod['status']['phase'] in ('Running','Failed'):
        subprocess.run(KUB+['logs','-n','video-summary',pod['metadata']['name'],'-c','publisher','--tail=14'],check=True)
