"""Locate existing cricket context and annotation authorities without reindexing."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ=r'''import json,os,pathlib,sqlite3,sys,urllib.request,urllib.error,subprocess
sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
import psycopg
os.environ.setdefault('PGSERVICEFILE','/etc/photo-enrichment/pg_service.conf');os.environ.setdefault('PGPASSFILE','/etc/photo-enrichment/pgpass')
out={}
with psycopg.connect(service='photo_pipeline',connect_timeout=10) as db:
 db.execute('SET TRANSACTION READ ONLY');db.execute('SET LOCAL max_parallel_workers_per_gather=0')
 out['cricket_summaries']=db.execute("SELECT path,size_bytes,summary,model FROM catalog.media_summaries WHERE summary ILIKE '%cricket%' AND path ~* '\\.(mp4|mov|avi|m4v|mts|mkv)$' LIMIT 30").fetchall()
 out['cricket_albums']=db.execute("SELECT path,name,size_bytes,album,description,kind FROM catalog.gphotos_album_dup WHERE album ILIKE '%cricket%' LIMIT 6").fetchall()
 out['annotation_kinds']=db.execute('SELECT action,count(*) FROM public.annotation_history GROUP BY action').fetchall()
 out['face_sources']=db.execute('SELECT label_source,count(*) FROM public.faces GROUP BY label_source').fetchall()
 out['media_context_samples']=db.execute("SELECT path,summary,model FROM public.photo_context WHERE status='complete' LIMIT 2").fetchall()
 for name in ('faces','openlabel_album_scene'):
  out[name+'_location']=db.execute('SELECT table_schema,table_name FROM information_schema.tables WHERE table_name=%s',(name,)).fetchall()
 out['dbs']=db.execute('SELECT datname FROM pg_database WHERE datallowconn').fetchall()
command=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=15s','-n','claudecodeui','exec','deployment/household-video-daft-video-driver','-c','driver','--','python','-c',"import urllib.request,json;print(json.dumps({k:json.load(urllib.request.urlopen('http://ollama-lb.ollama.svc.cluster.local/api/'+k,timeout=8)) for k in ('ps','tags')}))"]
p=subprocess.run(command,capture_output=True,text=True,timeout=20);out['incluster_ollama']={'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr[-1000:]}
print(json.dumps(out,default=str))'''

if __name__=='__main__':
    data=remote('pumped-piglet',READ,{})
    Path('/private/tmp/action-slice-cohort-contract.json').write_text(json.dumps(data,indent=2))
    print(json.dumps({'cricket_summaries':len(data['cricket_summaries']),'cricket_albums':len(data['cricket_albums']),
                      'annotation_kinds':data['annotation_kinds'],'face_sources':data['face_sources'],
                      'databases':data['dbs'],'ollama':{k:v for k,v in data.items() if k.startswith('https:')}}))
