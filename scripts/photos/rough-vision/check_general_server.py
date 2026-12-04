"""Read-only discovery of existing server validation runtimes; no installation."""
import json,sys,time
from pathlib import Path
from rollout_io import seal
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote
PROBE=r'''
import glob,json,os,subprocess
paths=sorted(set(glob.glob('/opt/photo-enrichment/*/bin/python')+glob.glob('/opt/photo-enrichment/*/venv/bin/python')+glob.glob('/var/lib/household-video/coordinator-v1/pg-client/*/bin/python')))
code='import importlib.util,json,sys,platform;print(json.dumps({"python":sys.executable,"version":list(sys.version_info[:3]),"machine":platform.machine(),"modules":{n:bool(importlib.util.find_spec(n)) for n in ("PIL","jsonschema","psycopg")}}))'
rows=[]
for path in paths:
 try:
  r=subprocess.run([path,'-c',code],capture_output=True,text=True,timeout=10)
  rows.append({'path':path,'exit':r.returncode,'result':json.loads(r.stdout) if r.returncode==0 else None})
 except (OSError,subprocess.TimeoutExpired):rows.append({'path':path,'unavailable':True})
print(json.dumps(rows))
'''
if __name__=='__main__':
 result=remote('pumped-piglet',PROBE,{})
 root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/general-slice/server-readiness'/str(time.time_ns())
 seal(root/'runtimes.json',encoded(result));print(json.dumps(result,indent=2))
