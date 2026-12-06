#!/usr/bin/env python3
"""Read API endpoint health and reader health without changing cluster state."""
import json,os,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import remote
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
print(subprocess.check_output(['kubectl','config','view','--minify','-o','jsonpath={.clusters[0].cluster.server}'],text=True))
print(json.dumps(remote('pumped-piglet',r'''
import json,subprocess
out={}
for name,cmd in {'health':['curl','--silent','--max-time','15','--unix-socket','/run/video-summary.sock','http://localhost/healthz'],
 'nodes':['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=10s','get','nodes','-o','wide']}.items():
 try:
  p=subprocess.run(cmd,capture_output=True,text=True,timeout=15);out[name]={'code':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
 except subprocess.TimeoutExpired:out[name]={'timeout':True}
print(json.dumps(out))
''',{})))
