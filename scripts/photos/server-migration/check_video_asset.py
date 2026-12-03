"""Verify canonical acceptance, actual PG query visibility, and every stored frame."""
import json
from pathlib import Path
import sys
import subprocess
import uuid
from start_handoff import remote

READ=r'''import hashlib,json,pathlib,sqlite3,subprocess,sys,time
asset=json.load(sys.stdin)['asset'];state=pathlib.Path('/var/lib/household-video/coordinator-v1')
runtime=pathlib.Path(json.loads((state/'relocation/source-closed.json').read_bytes())['runtime'])
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 job=db.execute('SELECT state,source_version,evidence_manifest FROM jobs WHERE asset=?',(asset,)).fetchone()
 outbox=list(db.execute('SELECT state,count(*) FROM temporal_index_outbox WHERE asset=? GROUP BY state',(asset,)))
command=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
 '--request-timeout=15s','-n','database','exec','-i','postgres-postgresql-0','--',
 'psql','-XqAt','-U','postgres','-d','photo_enrichment','-v','ON_ERROR_STOP=1']
sql="SELECT json_build_object('partitions',(SELECT coalesce(json_agg(p),'[]') FROM household_video_index.partitions p WHERE asset='"+asset+"'),'frames',(SELECT coalesce(json_agg(f),'[]') FROM household_video_index.frames f WHERE asset='"+asset+"'),'observations',(SELECT count(*) FROM household_video_index.observations WHERE asset='"+asset+"'));"
p=subprocess.run(command,input=sql,text=True,capture_output=True,timeout=25)
if p.returncode:raise RuntimeError('native_pg_query_unavailable')
projection=json.loads(p.stdout);frames=[]
for frame in projection['frames']:
 path=pathlib.Path(frame['frame_path'])
 with path.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
 if actual!=frame['frame_digest']:raise ValueError('native_pg_frame_digest_mismatch')
 frames.append({'path':str(path),'sha256':actual})
if job is not None and projection['partitions']:
 envelope=json.loads(pathlib.Path(job[2]).read_bytes());payload=envelope['payload']
 if hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()!=envelope['sha256']:raise ValueError('native_manifest_digest')
 if any(p['source_version']!=payload['source_sha256'] or p['payload_digest']!=envelope['sha256'] or pathlib.Path(p['manifest']).resolve()!=pathlib.Path(job[2]).resolve() for p in projection['partitions']):raise ValueError('pg_source_version_mismatch')
 if len(frames)!=len(payload['samples']):raise ValueError('pg_frame_completeness')
result={'observed':time.time(),'asset':asset,'canonical':{'state':job[0],'source_version':job[1],'manifest':job[2]} if job else None,
 'native_outbox':dict(outbox),'pg_partitions':len(projection['partitions']),'pg_observations':projection['observations'],
 'verified_pg_frames':frames}
print(json.dumps(result))'''

if __name__=='__main__':
    asset=str(uuid.UUID(sys.argv[1]))
    try:result=remote('pumped-piglet',READ,{'asset':asset})
    except subprocess.CalledProcessError as error:raise SystemExit(error.stderr) from None
    Path('/private/tmp/video-asset-'+asset+'.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
