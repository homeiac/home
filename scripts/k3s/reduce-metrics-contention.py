"""Reduce read-only DuckDB exporter CPU/IO fanout, preserving index execution."""
import ast,hashlib,json,os,subprocess,time
from pathlib import Path
if os.uname().nodename!='pumped-piglet':raise ValueError('host_scope')
path=Path('/opt/knowledge-index/export-metrics.py');raw=path.read_bytes();source=raw.decode()
needle='con = duckdb.connect(db, read_only=True)';addition=needle+'\n    con.execute("SET threads=1")  # Protect control-plane latency from observability scans.'
if source.count(needle)!=1:raise ValueError('exporter_source_contract')
def index():return subprocess.check_output(['systemctl','show','household-video-index','-p','MainPID','-p','ActiveState'],text=True)
before=index()
if 'ActiveState=active' not in before:raise ValueError('index_not_active')
folder=Path('/var/lib/k3s-control-plane-repair');folder.mkdir(exist_ok=True,mode=0o700)
backup=folder/('export-metrics-before-'+hashlib.sha256(raw).hexdigest()+'.py')
if not backup.exists():backup.write_bytes(raw)
changed=addition not in source
if changed:
    replacement=source.replace(needle,addition);ast.parse(replacement)
    subprocess.run(['systemctl','stop','knowledge-index-metrics.service'],check=True)
    tmp=path.with_suffix('.repair-tmp');tmp.write_text(replacement);tmp.chmod(path.stat().st_mode);tmp.replace(path)
    subprocess.run(['systemctl','start','--no-block','knowledge-index-metrics.service'],check=True)
after=index()
if before!=after:raise ValueError('index_identity_changed')
out={'observed':time.time(),'changed':changed,'backup':str(backup),'exporter_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'index':after,'index_restarts':0,'source_query_changed':False,'duckdb_query_threads':1}
(folder/'metrics-contention-repaired.json').write_text(json.dumps(out));print(json.dumps(out))
