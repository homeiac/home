"""Read Immich detection/recognition state for one video's archived frames."""
import argparse,json,subprocess
from uuid import UUID
from query_video_example import BOOT,remote

API=r'''
import fs from 'node:fs/promises';
const key=(await fs.readFile('/credentials/api-key','utf8')).trim();
const base=process.env.IMMICH_URL||'http://immich-server:2283/api';
const result={};
for(const [name,path] of [['config','/system-config'],['jobs','/jobs']]){
 const r=await fetch(base+path,{headers:{'x-api-key':key},signal:AbortSignal.timeout(10000)});
 if(!r.ok){result[name]={http_status:r.status};continue;}
 const value=await r.json();
 if(name==='config'){
  const f=value.machineLearning?.facialRecognition||{};
  result[name]=Object.fromEntries(['enabled','modelName','minScore','minFaces','maxDistance'].filter(k=>k in f).map(k=>[k,f[k]]));
 }else result[name]=Object.fromEntries(Object.entries(value).filter(([k])=>/face|recogn/i.test(k)));
}
console.log(JSON.stringify(result));
'''
READ=BOOT+r'''
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 frames=[r[0] for r in db.execute("SELECT DISTINCT f.frame_asset::text FROM household_video_native_faces f JOIN household_video_index.partition_data n ON n.asset=f.asset AND n.source_version=f.evidence->>'source_sha256' WHERE f.asset=%s",(p['asset'],)).fetchall()]
if not frames:raise ValueError('no_current_face_frames')
from uuid import UUID
ids=','.join("'"+str(UUID(x))+"'" for x in frames)
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','--request-timeout=15s','-n','immich-pilot','exec','-i']
sql="""BEGIN READ ONLY;SET LOCAL statement_timeout='10s';
SELECT json_build_object('columns',(SELECT json_object_agg(table_name,cols) FROM
 (SELECT table_name,json_agg(column_name) cols FROM information_schema.columns WHERE table_name IN ('asset_face','face_search','asset_job_status') GROUP BY table_name) c),
 'frame_status',(SELECT json_build_object('detection_complete',count(*) FILTER (WHERE j.\"facesRecognizedAt\" IS NOT NULL),'total',count(*)) FROM asset_job_status j WHERE j.\"assetId\" IN ("""+ids+""")),
 'visibility',(SELECT json_agg(v) FROM (SELECT a.visibility,count(*) FROM asset a WHERE a.id IN ("""+ids+""") GROUP BY 1) v),
 'embeddings',(SELECT count(*) FROM face_search s JOIN asset_face f ON f.id=s.\"faceId\" WHERE f.\"assetId\" IN ("""+ids+""")),
 'faces',(SELECT json_agg(v) FROM (SELECT to_jsonb(f)->>'personGroupId' person_group,to_jsonb(f)->>'personId' person_id,count(*) FROM asset_face f WHERE f.\"assetId\" IN ("""+ids+""") GROUP BY 1,2) v));ROLLBACK;"""
r=subprocess.run(k+['deploy/immich-postgres','--','psql','-XAt','-v','ON_ERROR_STOP=1','-U','immich','-d','immich','-c',sql.removesuffix('ROLLBACK;')],capture_output=True,text=True,timeout=20,check=True)
start=r.stdout.find('{')
if start<0:raise RuntimeError('unexpected_readback:'+repr(r.stdout[:300]))
data=json.JSONDecoder().raw_decode(r.stdout[start:])[0]
v=subprocess.run(k+['deploy/immich-sync','--','node','--input-type=module','-'],input=p['api'],capture_output=True,text=True,timeout=22,check=True)
print(json.dumps({'frames':len(frames),'database':data,'api':json.loads(v.stdout)}))
'''
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--asset',required=True,type=lambda v:str(UUID(v)))
    args=parser.parse_args()
    try:print(json.dumps(remote('pumped-piglet',READ,{'asset':args.asset,'api':API}),indent=2))
    except subprocess.CalledProcessError as exc:raise SystemExit((exc.stderr or 'Remote read failed')[-1500:]) from None
