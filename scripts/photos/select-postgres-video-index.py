"""Server-owned direct selector: keep baseline until PG baseline commits, then select now."""
import ast,hashlib,json,sys
from pathlib import Path
repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'scripts/photos'))
s=__import__('importlib.util',fromlist=['']).spec_from_file_location('control',repo/'scripts/photos/postgres-video-index-control.py');m=__import__('importlib.util',fromlist=['']).module_from_spec(s);s.loader.exec_module(m)
p=m.packet(repo);p['stage_only']=False
source=repo/'gitops/clusters/homelab/apps/photo-enrichment/video-index-worker/install.py';tree=ast.parse(source.read_text());install=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='remote' for t in n.targets))
SELECTOR='''import importlib.util,io,json,pathlib,sys,time\np=json.loads(pathlib.Path(sys.argv[1]).read_bytes());root=pathlib.Path('/var/lib/household-video/coordinator-v1');files={'indexer.py':p['packet']['source'],**p['packet']['pg_files']};pin=__import__('hashlib').sha256(json.dumps(files,sort_keys=True).encode()).hexdigest();sys.path.insert(0,str(root/'index-releases'/pin))\nfrom pg_index import Postgres\nwhile True:\n try:\n  Postgres().ready();break\n except (RuntimeError,ValueError):time.sleep(2)\nprint(json.dumps({'selection_started':time.time(),'bundle':pin}),flush=True)\nsys.stdin=io.StringIO(json.dumps(p['packet']));exec(compile(p['installer'],'qualified_pg_installer','exec'))\n'''
CODE=r'''import hashlib,json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1');pin=hashlib.sha256(p['selector'].encode()+json.dumps(p['packet'],sort_keys=True).encode()+p['installer'].encode()).hexdigest();folder=root/'pg-selectors'/pin;folder.mkdir(parents=True,exist_ok=True,mode=0o700)
for name,data in [('select.py',p['selector']),('packet.json',json.dumps({'packet':p['packet'],'installer':p['installer']}))]:
 f=folder/name
 if f.exists():assert f.read_text()==data
 else:f.write_text(data);f.chmod(0o600)
unit='household-video-index-pg-select-'+pin[:12]
if subprocess.run(['systemctl','is-active','--quiet',unit]).returncode!=0:
 subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=StandardOutput=append:'+str(folder/'selection.log'),'--property=StandardError=append:'+str(folder/'selection.log'),'/usr/bin/python3',str(folder/'select.py'),str(folder/'packet.json')],check=True)
print(json.dumps({'observed':time.time(),'unit':unit,'folder':str(folder),'baseline_kept_until_pg_ready':True}))'''
v=m.remote('pumped-piglet',CODE,{'packet':p,'installer':install,'selector':SELECTOR});Path('/private/tmp/video-pg-direct-selector.json').write_text(json.dumps(v));print(json.dumps(v))
