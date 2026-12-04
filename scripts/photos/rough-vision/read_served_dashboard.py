"""Retain served Grafana revision and actual rough-panel Prometheus query values."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import time
from rollout_io import seal,pin
from rollout_contract import encoded

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--uid',default='household-video-daft');a=p.parse_args();repo=Path(__file__).resolve().parents[3]
 spec=importlib.util.spec_from_file_location('reader',repo/'scripts/knowledge-index/read-workload-dashboard.py');reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
 code=reader.READ.replace("'panels':results}","'panels':results,'dashboard':dashboard}")
 ids=list(range(24001,24010)) if a.uid=='household-video-daft' else list(range(24001,24009))
 r=subprocess.run(['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=30s','-n','monitoring','exec','-i','deployment/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard','--','python','-c',code],input=json.dumps([a.uid,ids,{'rough_profile':'07b6e28b7469a73e'},time.time()]),capture_output=True,text=True,timeout=180)
 if r.returncode:raise RuntimeError(r.stderr)
 data=json.loads(r.stdout);root=repo/'scripts/photos/daft-results/private/rough-vision/rollout/dashboard-readbacks'/str(time.time_ns())
 seal(root/'readback.json',encoded(data));seal(root/'dashboard.json',encoded(data['dashboard']))
 print(json.dumps({'uid':a.uid,'version':data['version'],'path':str(root),'readback_sha256':pin(root/'readback.json'),
  'panels':[{'title':p['title'],'values':[{k:s[k] for k in ('metric','value') if k in s} for t in p['targets'] for s in t['series']]} for p in data['panels']]},indent=2))
