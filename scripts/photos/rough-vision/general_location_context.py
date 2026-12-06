"""Read recorded location and already saved GPS enrichment for video prompts.

No geocoder/provider requests, inference, queue operations or database writes.
The Immich API key stays inside the existing sync pod. Reference text is data.
"""
import hashlib
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
import subprocess
from typing import Any, Callable
from uuid import UUID
from general_contract import LOCATION_POLICY

SNAPSHOT = Path('/local-3TB-backup/photo-enrichment/luna-backfill/immich-context.sqlite3')

API = r'''
import fs from 'node:fs/promises';
const key=(await fs.readFile('/credentials/api-key','utf8')).trim();
const base=process.env.IMMICH_URL||'http://immich-server:2283/api';
const r=await fetch(base+'/assets/'+packet.asset,{headers:{'x-api-key':key},signal:AbortSignal.timeout(8000)});
if(!r.ok)throw Error('asset_metadata_read_failed');
const a=await r.json();if(a.id!==packet.asset)throw Error('asset_identity_mismatch');
const e=a.exifInfo||{};
let faces=null;
if(packet.include_original_faces){
 try {
  const response=await fetch(base+'/faces?id='+packet.asset,{headers:{'x-api-key':key},signal:AbortSignal.timeout(8000)});
  if(response.ok)faces=(await response.json()).filter(f=>f.id&&f.person?.id).map(f=>({
   face_id:f.id,person_id:f.person.id,person_name:f.person.name||null}));
 } catch (_) { faces=null; }
}
console.log(JSON.stringify({asset:a.id,latitude:e.latitude??null,longitude:e.longitude??null,
 original_faces:faces,
 place:{city:e.city||null,state:e.state||null,country:e.country||null}}));
'''

def read_asset_location(asset: str, *, include_original_faces: bool = False) -> dict:
    """Read the original asset's metadata and optional existing person assignments."""
    asset=str(UUID(asset))
    command=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
             '--request-timeout=10s','-n','immich-pilot','exec','-i','deploy/immich-sync',
             '--','node','--input-type=module','-']
    try:
        packet={'asset':asset,'include_original_faces':include_original_faces}
        result=subprocess.run(command,input='const packet='+json.dumps(packet)+';\n'+API,
                              capture_output=True,text=True,timeout=20 if include_original_faces else 12,check=True)
        value=json.loads(result.stdout)
    except (OSError,subprocess.SubprocessError,json.JSONDecodeError):
        return {'asset':asset,'status':'read_error'}
    if value.get('asset')!=asset:raise ValueError('location_asset_mismatch')
    return {**value,'status':'read'}

def coordinates(lat: object, lon: object) -> tuple[float,float] | None:
    """Match the existing nearby-place cache's valid coordinate domain."""
    if type(lat) not in (int,float) or type(lon) not in (int,float):return None
    if not math.isfinite(lat) or not math.isfinite(lon) or not -90<=lat<=90 or not -180<=lon<=180 or (lat==0 and lon==0):return None
    return float(lat),float(lon)

def place_cache_key(lat: float, lon: float) -> str:
    """Use photo_enrichment.places' existing v1/1,500m rounded-GPS key."""
    return hashlib.sha256(json.dumps(['wikimedia-nearby-v1',round(lat,3),round(lon,3),1500]).encode()).hexdigest()

def load(db: Any, spec: dict, aliases: list[str], *, metadata_reader: Callable[[str],dict]=read_asset_location,
         snapshot: Path = SNAPSHOT) -> dict:
    """Gather only matched, existing context with explicit source and availability."""
    path,_,size,*_=json.loads(spec['source_version'])
    paths=sorted({path,path.removeprefix('/external/gphotos/'),*aliases})
    saved_immich=[];locations=[];enrichment=[];snapshot_state='missing_snapshot'
    if snapshot.is_file():
        try:
            with closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro',uri=True)) as saved:
                saved.execute('PRAGMA query_only=ON')
                for alias in paths:
                    for name,metadata in saved.execute('SELECT path,metadata FROM context WHERE path=? AND size=?',(alias,size)):
                        saved_immich.append({'path':name,'size_bytes':size,'metadata':json.loads(metadata),
                            'authority':'existing_Immich_metadata_snapshot','binding':'path_alias_and_size_hint'})
            snapshot_state='matched' if saved_immich else 'no_matching_record'
        except (sqlite3.DatabaseError,json.JSONDecodeError):
            saved_immich=[];snapshot_state='read_error'
    present=db.execute("SELECT to_regclass('public.enriched_media') IS NOT NULL, to_regclass('public.photo_context') IS NOT NULL, to_regclass('public.photo_place_cache') IS NOT NULL").fetchone()
    if present[0]:
        for name,lat,lon,source in db.execute("SELECT path,to_jsonb(m)->'latitude',to_jsonb(m)->'longitude',to_jsonb(m)->'gps_source' FROM enriched_media m WHERE size_bytes=%s AND path=ANY(%s)",(size,paths)).fetchall():
            if coordinates(lat,lon):locations.append({'path':name,'latitude':lat,'longitude':lon,
                'source':source or 'enriched_media','binding':'path_alias_and_size_hint','scope':'video'})
    if present[1]:
        rows=db.execute("SELECT path,input_hash,input,summary,context,model,updated_at::text FROM photo_context WHERE size_bytes=%s AND path=ANY(%s) AND status='done' ORDER BY path",(size,paths)).fetchall()
        for name,revision,inp,summary,context,model,updated in rows:
            gps=coordinates(inp.get('latitude'),inp.get('longitude'))
            if gps is None:continue  # People-only context is not GPS enrichment.
            enrichment.append({'source':'photo_context','path':name,'size_bytes':size,
                'input_hash':revision,'latitude':gps[0],'longitude':gps[1],
                'summary':summary,'nearby_candidates':(context or {}).get('candidates',[]),
                'model':model,'updated_at':updated,'binding':'path_alias_and_size_hint',
                'authority':'saved_model_suggestion_and_nearby_candidates','scope':'video'})
    recorded=metadata_reader(spec['asset'])
    if recorded.get('asset')!=spec['asset']:raise ValueError('location_asset_mismatch')
    gps=coordinates(recorded.get('latitude'),recorded.get('longitude'))
    place=recorded.get('place') or {}
    if gps or any(place.get(k) for k in ('city','state','country')):
        locations.insert(0,{'asset':spec['asset'],'source':'immich_original_asset_metadata',
            'latitude':gps[0] if gps else None,'longitude':gps[1] if gps else None,
            'place':place,'binding':'verified_immich_asset_id','scope':'video'})
    cache_keys=set()
    for row in locations:
        point=coordinates(row.get('latitude'),row.get('longitude'))
        if point and present[2]:
            key=place_cache_key(*point)
            if key in cache_keys:continue
            cache_keys.add(key)
            cached=db.execute('SELECT context,retrieved_at::text FROM photo_place_cache WHERE key=%s',(key,)).fetchone()
            if cached:enrichment.append({'source':'photo_place_cache','cache_key':key,
                'nearby_candidates':cached[0].get('candidates',[]),'retrieved_at':cached[1],
                'latitude':point[0],'longitude':point[1],
                'binding':'rounded_camera_GPS_1500m_neighborhood','authority':'nearby_candidates_not_verified_subjects','scope':'video'})
    return {'saved_immich':saved_immich,'saved_locations':locations,'original_faces':recorded.get('original_faces'),
        'saved_gps_enrichment':enrichment,'location_policy':LOCATION_POLICY,
        'availability':{'recorded_location':'available' if locations else 'read_error' if recorded.get('status')=='read_error' else 'no_recorded_location',
                        'gps_enrichment':'available' if enrichment else 'no_matching_saved_enrichment',
                        'immich_snapshot':snapshot_state},'new_location_provider_calls':0}
