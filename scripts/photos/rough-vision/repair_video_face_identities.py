"""Repair native recognition eligibility for one source-bound video's keyframes.

Back up visibility before API updates. Only recorded keyframe assets are eligible;
original videos/photos and unrelated library assets are never selected.
"""
import argparse
import json
from pathlib import Path
from uuid import UUID
from query_video_example import BOOT,remote
from rollout_io import seal
from enrichment_repository import encoded

READ=BOOT+r'''
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 rows=db.execute("SELECT f.frame_asset::text,f.evidence FROM household_video_native_face_frames f JOIN household_video_index.partition_data n ON n.asset=f.asset AND n.source_version=f.evidence->>'source_sha256' WHERE f.asset=%s ORDER BY f.sample_id",(p['asset'],)).fetchall()
 if not rows:raise ValueError('no_current_keyframes')
 ids=sorted({r[0] for r in rows})
 if p['asset'] in ids:raise ValueError('original_is_not_a_keyframe')
 if p.get('expected_ids') is not None and ids!=p['expected_ids']:raise ValueError('keyframe_membership_changed')
 if p.get('inventory_only'):
  print(json.dumps({'ids':ids}));sys.exit(0)
 if 'batch_ids' in p:
  if not set(p['batch_ids'])<=set(ids):raise ValueError('unknown_keyframe')
  ids=p['batch_ids']
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','-n','immich-pilot','exec','-i']
api="""
import fs from 'node:fs/promises';
const key=(await fs.readFile('/credentials/api-key','utf8')).trim();
const base=process.env.IMMICH_URL||'http://immich-server:2283/api';
async function call(path,options={}){const r=await fetch(base+path,{...options,headers:{'x-api-key':key,'Content-Type':'application/json'},signal:AbortSignal.timeout(10000)});if(!r.ok)throw Error('asset operation failed '+r.status);return r.status===204?null:r.json();}
const original=await call('/assets/'+packet.asset);const frames=[];
async function bounded(items,fn){let i=0;await Promise.all(Array.from({length:Math.min(6,items.length)},async()=>{while(i<items.length){const value=items[i++];await fn(value);}}));}
await bounded(packet.ids,async(id)=>{const a=await call('/assets/'+id);
 if(a.id!==id||a.ownerId!==original.ownerId||a.type!=='IMAGE'||!a.originalFileName.startsWith('cricket-frame-'))throw Error('keyframe binding');
 if(!['archive','timeline'].includes(a.visibility))throw Error('unexpected keyframe visibility');
 frames.push({id,visibility:a.visibility,faces:(await call('/faces?id='+id)).map(f=>({id:f.id,person:f.person?.id||null}))});});
frames.sort((a,b)=>a.id.localeCompare(b.id));
if(packet.apply){const ids=frames.filter(f=>f.visibility==='archive').map(f=>f.id);
 if(ids.length)await call('/assets',{method:'PUT',body:JSON.stringify({ids,visibility:'timeline'})});
 await bounded(frames,async(f)=>{f.visibility=(await call('/assets/'+f.id)).visibility;if(f.visibility!=='timeline')throw Error('visibility readback');});}
console.log(JSON.stringify({asset:packet.asset,frames}));
"""
r=subprocess.run(k+['deploy/immich-sync','--','node','--input-type=module','-'],input='const packet='+json.dumps({'asset':p['asset'],'ids':ids,'apply':p.get('apply',False)})+';\n'+api,capture_output=True,text=True,check=True,timeout=25)
print(r.stdout)
'''

SYNC=BOOT+r"""
import hashlib,time
links={f['id']:(row['id'],f['person']) for row in p['snapshot']['frames'] for f in row['faces']}
with database() as db:
 db.execute("SET LOCAL lock_timeout='5s'")
 db.execute('SELECT pg_advisory_xact_lock(%s)',(int(hashlib.sha256(('face-identity:'+p['asset']).encode()).hexdigest()[:15],16),))
 rows=db.execute("SELECT f.source_version,f.face_id::text,f.frame_asset::text FROM household_video_native_faces f JOIN household_video_index.partition_data n ON n.asset=f.asset AND n.source_version=f.evidence->>'source_sha256' WHERE f.asset=%s",(p['asset'],)).fetchall()
 for version,face,frame in rows:
  if face not in links or links[face][0]!=frame:raise ValueError('live_face_binding_changed')
 db.execute('SELECT pg_advisory_xact_lock(%s)',(int(hashlib.sha256(b'face-identity-schema-v1').hexdigest()[:15],16),))
 db.execute('''CREATE TABLE IF NOT EXISTS household_video_native_face_identity_history (
  asset text NOT NULL,source_version text NOT NULL,face_id uuid NOT NULL,frame_asset uuid NOT NULL,
  person_id uuid,identity_digest text NOT NULL,observed double precision NOT NULL,
  PRIMARY KEY(asset,source_version,face_id,identity_digest),
  FOREIGN KEY(asset,source_version,face_id) REFERENCES household_video_native_faces(asset,source_version,face_id))''')
 if not db.execute("SELECT to_regclass('public.household_video_native_face_identity_current')").fetchone()[0]:
  db.execute('''CREATE VIEW household_video_native_face_identity_current AS
   SELECT DISTINCT ON(asset,source_version,face_id) * FROM household_video_native_face_identity_history
   ORDER BY asset,source_version,face_id,observed DESC,identity_digest''')
 now=time.time()
 current={(version,str(face)):(str(person) if person else None,revision) for version,face,person,revision in db.execute(
  'SELECT source_version,face_id,person_id,identity_digest FROM household_video_native_face_identity_current WHERE asset=%s',(p['asset'],)).fetchall()}
 for version,face,frame in rows:
  person=links[face][1];prior=current.get((version,face))
  if prior is not None and prior[0]==person:continue
  sha=hashlib.sha256(json.dumps([p['asset'],version,face,frame,person,prior[1] if prior else None],sort_keys=True).encode()).hexdigest()
  db.execute('INSERT INTO household_video_native_face_identity_history VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING',
             (p['asset'],version,face,frame,person,sha,now))
 count=db.execute('''SELECT count(*),count(i.person_id),count(DISTINCT i.person_id)
  FROM household_video_native_face_identity_current i JOIN household_video_native_faces f
  USING(asset,source_version,face_id) JOIN household_video_index.partition_data n
  ON n.asset=f.asset AND n.source_version=f.evidence->>'source_sha256' WHERE i.asset=%s''',(p['asset'],)).fetchone()
 history=db.execute('SELECT count(*) FROM household_video_native_face_identity_history WHERE asset=%s',(p['asset'],)).fetchone()[0]
print(json.dumps({'stored_detections':count[0],'assigned_faces':count[1],'person_groups':count[2],'history_rows':history,'detection_evidence_unchanged':True}))
"""

PROBE=BOOT+r'''
k=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','-n','immich-pilot','exec','-i','deploy/immich-server','--','node','--input-type=module','-']
code="""import {createRequire} from 'node:module';
const require=createRequire('/usr/src/app/server/package.json');
const {Queue}=require('bullmq');
const {ConfigRepository}=await import('/usr/src/app/server/dist/repositories/config.repository.js');
const {QueueName,JobName}=await import('/usr/src/app/server/dist/enum.js');
const c=new ConfigRepository().getEnv().bull.config;
const q=new Queue(QueueName.FacialRecognition,{...c,connection:{...c.connection,connectTimeout:3000,maxRetriesPerRequest:1,retryStrategy:()=>null}});
q.on('error',()=>{});
try{
 const jobs=[];
 for(const id of packet.faces||[]){
  const job=await q.add(JobName.FacialRecognition,{id,deferred:false},{jobId:'video-keyframe-v1-'+id,removeOnComplete:false,removeOnFail:false,attempts:1});
  jobs.push({id:job.id,state:await job.getState()});
 }
 console.log(JSON.stringify({queue:QueueName.FacialRecognition,paused:await q.isPaused(),counts:await q.getJobCounts(),jobs}));
}catch(e){console.log(JSON.stringify({error:e.code||e.name}));}finally{await q.close();process.exit(0);}"""
code='const packet='+json.dumps({'faces':p.get('faces',[])})+';\n'+code
r=subprocess.run(k,input=code,capture_output=True,text=True,timeout=15)
if r.returncode:print(json.dumps({'error':r.stderr[-1600:]}))
else:print(r.stdout)
'''

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--asset',required=True,type=lambda v:str(UUID(v)))
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--probe',action='store_true');parser.add_argument('--apply',action='store_true')
    parser.add_argument('--sync-links',action='store_true',help='Save verified live person references in additive PostgreSQL identity history')
    args=parser.parse_args()
    request={'asset':args.asset}
    if args.apply:
        before=json.loads((args.output/'before.json').read_bytes())
        if before['asset']!=args.asset:raise ValueError('backup_owner')
        request.update(apply=True,expected_ids=sorted(f['id'] for f in before['frames']))
    if args.probe:
        print(json.dumps(remote('pumped-piglet',PROBE,request)));return
    ids=remote('pumped-piglet',READ,{**request,'inventory_only':True})['ids']
    value={'asset':args.asset,'frames':[]}
    for offset in range(0,len(ids),100):
        batch=remote('pumped-piglet',READ,{**request,'expected_ids':ids,'batch_ids':ids[offset:offset+100]})
        value['frames'].extend(batch['frames'])
    if args.apply:
        (args.output/'after-visibility.json').write_bytes(encoded(value))
        faces=sorted({str(UUID(f['id'])) for row in value['frames'] for f in row['faces'] if not f['person']})
        queued=remote('pumped-piglet',PROBE,{'faces':faces})
        (args.output/'recognition-jobs.json').write_bytes(encoded(queued))
        if queued.get('error'):raise RuntimeError('recognition_queue_failed')
        print(json.dumps({'recognition_jobs':len(queued['jobs'])}))
    elif not (args.output/'before.json').exists():seal(args.output/'before.json',encoded(value))
    else:(args.output/'readback.json').write_bytes(encoded(value))
    if args.sync_links:
        synced=remote('pumped-piglet',SYNC,{'asset':args.asset,'snapshot':value})
        (args.output/'identity-sync.json').write_bytes(encoded(synced));print(json.dumps(synced))
    print(json.dumps({'frames':len(value['frames']),'faces':sum(len(f['faces']) for f in value['frames']),
        'assigned_faces':sum(bool(f['person']) for row in value['frames'] for f in row['faces']),
        'person_groups':len({f['person'] for row in value['frames'] for f in row['faces'] if f['person']}),
        'visibility':sorted({f['visibility'] for f in value['frames']})}))

if __name__=='__main__':
    try:main()
    except __import__('subprocess').CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'Remote operation failed')[-1400:]) from None
