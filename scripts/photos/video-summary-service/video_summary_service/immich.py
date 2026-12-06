"""Read saved Immich location, names and OCR for exact source and keyframe IDs."""

import json
import os
import psycopg
import subprocess
from uuid import UUID

from .context import KUBECTL, coordinates, place_cache_key, place_label


def records(sources: dict) -> dict:
    """Return only recorded metadata from the original and owner-matched frames."""
    ids = ','.join(f"('{UUID(video)}'::uuid,'{UUID(asset)}'::uuid)"
                   for video, assets in sources.items() for asset in assets)
    if not ids:
        return {}
    sql = f'''BEGIN READ ONLY;
    SET LOCAL statement_timeout='15s';
    WITH requested(video,asset) AS (VALUES {ids})
    SELECT json_build_object('video',v.id,'asset',a.id,'filename',a."originalFileName",
      'location',json_build_object('latitude',e.latitude,'longitude',e.longitude,
        'place',json_build_object('city',e.city,'state',e.state,'country',e.country)),
      'capture_metadata',to_jsonb(e),'tags',coalesce(tags.items,'[]'::jsonb),
      'ocr_checked',j."ocrAt" IS NOT NULL,
      'ocr',coalesce(ocr.values,'[]'::jsonb),'faces',coalesce(faces.values,'[]'::jsonb))
    FROM requested r JOIN asset v ON v.id=r.video AND v."deletedAt" IS NULL
    JOIN asset a ON a.id=r.asset AND a."ownerId"=v."ownerId" AND a."deletedAt" IS NULL
    LEFT JOIN asset_exif e ON e."assetId"=a.id
    LEFT JOIN asset_job_status j ON j."assetId"=a.id
    LEFT JOIN LATERAL (
      SELECT jsonb_agg(to_jsonb(t) ORDER BY t.id) items
      FROM tag_asset l JOIN tag t ON t.id=l."tagId" AND t."userId"=a."ownerId"
      WHERE l."assetId"=a.id
    ) tags ON true
    LEFT JOIN LATERAL (
      SELECT jsonb_agg(jsonb_build_object('id',o.id,'text',o.text,
          'polygon',ARRAY[o.x1,o.y1,o.x2,o.y2,o.x3,o.y3,o.x4,o.y4]) ORDER BY o.y1,o.x1,o.id) values
      FROM asset_ocr o WHERE o."assetId"=a.id AND o."isVisible" AND btrim(o.text)<>''
    ) ocr ON true
    LEFT JOIN LATERAL (
      SELECT jsonb_agg(jsonb_build_object('face_id',f.id,'person_id',f."personGroupId",'name',nullif(btrim(p.name),''),
         'box',ARRAY[f."boundingBoxX1",f."boundingBoxY1",f."boundingBoxX2",f."boundingBoxY2"],
         'image_size',ARRAY[f."imageWidth",f."imageHeight"]) ORDER BY f.id) values
      FROM asset_face f LEFT JOIN person p ON p."personGroupId"=f."personGroupId"
          AND p."ownerId"=a."ownerId" AND NOT p."isHidden"
      WHERE f."assetId"=a.id AND f."ownerId"=a."ownerId" AND f."deletedAt" IS NULL AND f."isVisible"
          AND (f."personGroupId" IS NULL OR p."personGroupId" IS NOT NULL)
    ) faces ON true;
    ROLLBACK;'''
    if os.environ.get('VIDEO_SUMMARY_IMMICH_SERVICE'):
        with psycopg.connect(service=os.environ['VIDEO_SUMMARY_IMMICH_SERVICE'],
                             connect_timeout=10, autocommit=True) as db:
            with db.transaction():
                db.execute('SET TRANSACTION READ ONLY')
                db.execute("SET LOCAL statement_timeout='15s'")
                query = sql[sql.index('WITH requested'):sql.rindex('ROLLBACK;')].strip().rstrip(';')
                return {(r['video'], r['asset']): r for (r,) in db.execute(query).fetchall()}
    command = KUBECTL + ['-n','immich-pilot','exec','-i','deploy/immich-postgres','--',
                         'psql','-XqAt','-v','ON_ERROR_STOP=1','-U','immich','-d','immich']
    result = subprocess.run(command,input=sql,text=True,capture_output=True,timeout=25,check=True)
    return {(r['video'],r['asset']):r for r in map(json.loads,result.stdout.splitlines())}


def enrich(results: list[dict]) -> None:
    """Supplement the saved summary with current exact Immich records, without writes."""
    sources = {item['asset']:dict.fromkeys([item['asset'],*(f['asset'] for f in item['linked_keyframes'])])
               for item in results}
    entries = [(video,asset) for video, assets in sources.items() for asset in assets]
    found = {}
    try:
        for offset in range(0,len(entries),300):
            batch = {}
            for video,asset in entries[offset:offset+300]:
                batch.setdefault(video,[]).append(asset)
            found.update(records(batch))
    except (OSError,ValueError,subprocess.SubprocessError,psycopg.Error) as exc:
        for item in results:
            item['immich_saved_context'] = {'status':'read_unavailable','error_type':type(exc).__name__}
        return
    for item in results:
        video = item['asset']
        frames = {f['asset']:f for f in item['linked_keyframes']}
        rows = [{**entry,'sample':frames.get(asset)}
                for asset in sources[video] if (entry:=found.get((video,asset)))]
        original = found.get((video,video))
        item['immich_saved_context'] = {'status':'available' if original else 'original_missing',
            'requested_assets':len(sources[video]),'returned_assets':len(rows),'records':rows}
        if not original:
            continue
        location = original['location']
        if place_label(location) or (location['latitude'] is not None and location['longitude'] is not None):
            item['recorded_location'] = {**location,'source':'immich_original_asset_metadata','asset':video,
                                         'binding':'verified_immich_asset_id','scope':'video'}
            item['location_status'] = 'available'
        elif not item['recorded_location']:
            item['location_status'] = 'no_recorded_location'
        people = {}
        for row in rows:
            for face in row['faces']:
                if not face['name']:
                    continue
                person = people.setdefault(face['person_id'],{'person_id':face['person_id'],
                    'name':face['name'],'authority':'Immich','evidence':[]})
                sample = row['sample']
                person['evidence'].append({**face,'asset':row['asset'],
                    'sample_id':sample['sample_id'] if sample else None,
                    'binding':'source_current_immich_keyframe' if sample else 'original_immich_asset'})
        item['people']['saved_name_snapshot'] = item['people']['named_people']
        item['people']['named_people'] = sorted(people.values(),key=lambda it:it['name'].casefold())
        label = place_label(item['recorded_location'])
        description = item['original_summary']['description']['value']
        names = ', '.join(dict.fromkeys(p['name'] for p in item['people']['named_people']))
        sentence = (f'Recorded location (Immich): {label}.' if label else None,
                    description if description != 'unknown' else None,
                    f'People linked in Immich: {names}.' if names else None)
        item['summary'] = ' '.join(x for x in sentence if x) or None


def gps_enrichment(db, results: list[dict]) -> None:
    """Read existing Wikimedia cache entries and retain saved indexing context."""
    keys = {}
    for item in results:
        record = item['recorded_location'] or {}
        point = coordinates(record.get('latitude'),record.get('longitude'))
        if point:
            keys[item['asset']] = place_cache_key(*point)
    cache_exists = bool(keys and db.execute("SELECT to_regclass('public.photo_place_cache')").fetchone()[0])
    cached = {}
    if cache_exists:
        rows = db.execute('SELECT key,context,retrieved_at::text FROM photo_place_cache WHERE key=ANY(%s)',
                          (list(set(keys.values())),)).fetchall()
        cached = {key:{'cache_key':key,'context':context,'retrieved_at':when} for key,context,when in rows}
    for item in results:
        saved = item['saved_result'].get('shared',{}).get('context',{})
        sources = [saved,*item['saved_context'].get('existing_context',[])]
        inherited = [value for source in sources if isinstance(source,dict)
                     for value in source.get('saved_gps_enrichment',[])]
        key = keys.get(item['asset'])
        item['gps_enrichment'] = {
            'indexed_context':list({json.dumps(r,sort_keys=True):r for r in inherited}.values()),
            'wikimedia_nearby':cached.get(key),
            'status':('cache_hit' if key in cached else 'no_recorded_gps' if not key else
                      'cache_miss' if cache_exists else 'cache_unavailable'),
            'nearby_authority':'Nearby candidates from saved context, separate from recorded location',
        }
