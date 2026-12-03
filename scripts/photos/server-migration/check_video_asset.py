"""Verify canonical acceptance, actual PG query visibility, and every stored frame."""
import json
from pathlib import Path
import sys
import subprocess
import argparse
import uuid
from start_handoff import remote

READ=r'''import hashlib,json,pathlib,sqlite3,subprocess,sys,time
packet=json.load(sys.stdin);asset=packet['asset'];state=pathlib.Path('/var/lib/household-video/coordinator-v1')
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
if packet.get('require_complete'):
 if job is None or job[0]!='complete' or len(projection['partitions'])!=1:raise ValueError('native_video_not_complete_and_indexed')
 directory=pathlib.Path('/var/lib/household-video-daft/verification');directory.mkdir(mode=0o700,parents=True,exist_ok=True)
 target=directory/('native-'+asset+'-'+str(time.time_ns())+'.json');target.write_text(json.dumps(result,sort_keys=True))
 result['verification_receipt']=str(target)
print(json.dumps(result))'''

def verify(asset,require_complete=False):
    """Verify this exact asset and retain a successful strict proof on Piglet."""
    asset=str(uuid.UUID(asset))
    try:result=remote('pumped-piglet',READ,{'asset':asset,'require_complete':require_complete})
    except subprocess.CalledProcessError as error:raise RuntimeError(asset+': '+error.stderr[-2000:]) from None
    Path('/private/tmp/video-asset-'+asset+'.json').write_text(json.dumps(result,indent=2))
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('asset');parser.add_argument('--require-complete',action='store_true')
    args=parser.parse_args();result=verify(args.asset,args.require_complete)
    # Keep the complete per-file proof in the private/local and server receipts.
    # A long video can have thousands of paths; the CLI reports their count.
    result['verified_pg_frame_count']=len(result.pop('verified_pg_frames'))
    print(json.dumps(result))
