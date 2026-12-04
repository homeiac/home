"""Observe configured floors and actual co-tenants without dumping credentials."""
import json
from pathlib import Path
import subprocess
import sys
import time
from rollout_io import seal
from rollout_contract import encoded
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''
import json,pathlib,sqlite3,subprocess,time
root=pathlib.Path('/var/lib/household-video/coordinator-v1');result={}
for name in ('provider-config.json','mac-slave/config.json'):
 p=root/name
 if p.exists():
  d=json.loads(p.read_bytes());result[name]={k:d.get(k) for k in ('backend','worker','slots','registered_backends')}
  result[name]['backends']={k:{x:v.get(x) for x in ('offered_increment','admission_basis','session','runtime')} for k,v in d.get('backends',{}).items()}
luna=pathlib.Path('/local-3TB-backup/photo-enrichment/luna-backfill')
result['luna_files']=[p.name for p in luna.iterdir()] if luna.is_dir() else []
for p in (pathlib.Path('/opt/knowledge-index/luna-backfill/policy.json'),luna/'policy.json'):
 if p.is_file():result[str(p)]=json.loads(p.read_bytes())
for p in luna.glob('*.sqlite3'):
 with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as db:
  db.execute('PRAGMA query_only=ON');tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
  result[p.name]={'tables':tables}
  if 'jobs' in tables:
   cols=[r[1] for r in db.execute('PRAGMA table_info(jobs)')];result[p.name]['job_columns']=cols
   if 'state' in cols:result[p.name]['states']=db.execute('SELECT state,count(*) FROM jobs GROUP BY state').fetchall()
result['python_runtimes']={}
for exe in ('/usr/bin/python3','/opt/photo-enrichment/context/venv/bin/python'):
 if pathlib.Path(exe).exists():
  x=subprocess.run([exe,'-c',"import importlib.util,json,sys; print(json.dumps({'python':sys.version.split()[0],'otel':bool(importlib.util.find_spec('opentelemetry'))}))"],capture_output=True,text=True,timeout=10)
  result['python_runtimes'][exe]={'exit':x.returncode,'result':x.stdout.strip()}
result['observed']=time.time();print(json.dumps(result))
'''

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]/'daft-results/private/rough-vision/rollout'/str(time.time_ns())
    mac={}
    for name,cmd in {'memory':['vm_stat'],'pressure':['memory_pressure','-Q'],'disk':['df','-k',str(root.parent)],
        'processes':['ps','-axo','pid=,pcpu=,rss=,comm=']}.items():
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
        mac[name]={'exit':r.returncode,'output':r.stdout}
    server=remote('pumped-piglet',READ,{})
    seal(root/'capacity.json',encoded({'mac':mac,'server':server,'observed':time.time()}))
    print(json.dumps({'path':str(root/'capacity.json'),'pressure':mac['pressure'],'disk':mac['disk'],'server':server},indent=2))
