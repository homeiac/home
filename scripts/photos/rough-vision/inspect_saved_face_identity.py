"""Compare saved face/person links with live Immich using read-only requests.

Usage: python3 scripts/photos/rough-vision/inspect_saved_face_identity.py --asset UUID
Credentials remain in the existing sync pod. Only aggregate results are printed.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
from uuid import UUID

from query_video_example import BOOT, remote

API = r'''
import fs from 'node:fs/promises';
const key=(await fs.readFile('/credentials/api-key','utf8')).trim();
const base=process.env.IMMICH_URL||'http://immich-server:2283/api';
async function get(path){
 const r=await fetch(base+path,{headers:{'x-api-key':key},signal:AbortSignal.timeout(15000)});
 if(!r.ok)throw Error('Immich read HTTP '+r.status);
 return r.json();
}
const original=await get('/assets/'+packet.asset);
if(original.id!==packet.asset)throw Error('asset identity mismatch');
const result=[];
for(let start=0;start<packet.frames.length;start+=8){
 const batch=await Promise.all(packet.frames.slice(start,start+8).map(async id=>{
  const faces=await get('/faces?id='+id);
  return faces.map(f=>({face_id:f.id,person_id:f.person?.id||null,
   frame_asset:id,box:[f.boundingBoxX1,f.boundingBoxY1,f.boundingBoxX2,f.boundingBoxY2],
   image_extent:[f.imageWidth,f.imageHeight],
   person_group_id:f.personGroupId||null,top_person_id:f.personId||null,
   fields:Object.keys(f).sort(),person_fields:f.person?Object.keys(f.person).sort():[]}));
 }));
 result.push(...batch.flat());
}
const exif=original.exifInfo||{};
console.log(JSON.stringify({faces:result,asset_metadata:{
 city:exif.city||null,state:exif.state||null,country:exif.country||null,
 latitude:exif.latitude??null,longitude:exif.longitude??null,
 source:'live_immich_asset_metadata',asset:original.id}}));
'''

READ = BOOT + r'''
import collections,time
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 rows=db.execute("SELECT f.face_id::text,f.frame_asset::text,f.evidence->>'person_id',f.observed FROM household_video_native_faces f JOIN household_video_index.partition_data n ON n.asset=f.asset AND n.source_version=f.evidence->>'source_sha256' WHERE f.asset=%s",(p['asset'],)).fetchall()
 if not rows:raise ValueError('no_source_current_faces')
 frames=sorted({r[1] for r in rows})
 packet={'asset':p['asset'],'frames':frames}
 script='const packet='+json.dumps(packet)+';\n'+p['api']
 run=subprocess.run(['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig','-n','immich-pilot','exec','-i','deploy/immich-sync','--','node','--input-type=module','-'],input=script,text=True,capture_output=True,timeout=25)
 if run.returncode:raise RuntimeError('Immich read failed: '+run.stderr[-400:])
 response=json.loads(run.stdout);live=response['faces'];by={r['face_id']:r for r in live}
 matched=[by[r[0]] for r in rows if r[0] in by]
 result={'asset':p['asset'],'asset_metadata':response['asset_metadata'],'observed':time.time(),'frames_checked':len(frames),'saved_faces':len(rows),
  'saved_person_links':sum(r[2] is not None for r in rows),'saved_observed_range':[min(r[3] for r in rows),max(r[3] for r in rows)],
  'live_faces':len(live),'matched_saved_face_ids':len(matched),
  'live_person_links':sum(bool(r['person_id']) for r in matched),
  'live_distinct_people':len({r['person_id'] for r in matched if r['person_id']}),
  'live_person_group_links':sum(bool(r['person_group_id']) for r in matched),
  'live_top_person_links':sum(bool(r['top_person_id']) for r in matched),
  'api_fields':sorted({f for r in live for f in r['fields']}),
  'person_fields':sorted({f for r in live for f in r['person_fields']})}
 if db.execute("SELECT to_regclass('public.household_video_native_face_identity_current') IS NOT NULL").fetchone()[0]:
  result['saved_current_identity_counts']=db.execute('SELECT count(*),count(person_id),count(DISTINCT person_id) FROM household_video_native_face_identity_current WHERE asset=%s',(p['asset'],)).fetchone()
 if p.get('include_links'):result['links']=matched
 print(json.dumps(result))
'''

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset',required=True,type=lambda value:str(UUID(value)))
    parser.add_argument('--output',type=Path,help='Private JSON snapshot including verified live person links')
    args=parser.parse_args()
    try:
        value=remote('pumped-piglet',READ,{'asset':args.asset,'api':API,'include_links':bool(args.output)})
        if args.output:
            os.umask(0o077)
            args.output.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            args.output.write_text(json.dumps(value,indent=2));args.output.chmod(0o600)
        print(json.dumps({k:v for k,v in value.items() if k!='links'},indent=2))
    except subprocess.CalledProcessError as exc:
        raise SystemExit((exc.stderr or 'Remote read failed').strip()) from None
