"""Query saved, occurrence-linked photo actions against live native Immich facts.

The immutable input is the existing action-residual reader projection, not model
output reinterpreted by this service. Only page details leave the database. Counts
and selection share one native MVCC snapshot. Missing evidence is never absence.
"""
import base64
import hashlib
import json
import time
from uuid import UUID

from .people_catalog import immich_reader

PROFILE = 'saved-photo-actions-v1'
GAPS = ('all', 'source_changed', 'no_native_faces', 'unnamed_face',
        'missing_individual_action', 'unresolved_participants', 'saved_evidence_withheld',
        'face_geometry_changed')
FILTERS = {'view': ('matches', 'gaps'), 'coverage': ('any', 'all'), 'gap': GAPS}


def options(value: dict) -> dict:
    """Validate the entire deterministic plan; no arbitrary predicates or SQL."""
    if not isinstance(value, dict) or set(value) != set(FILTERS):
        raise ValueError('invalid_photo_action_options')
    if any(value[k] not in allowed for k, allowed in FILTERS.items()):
        raise ValueError('invalid_photo_action_option')
    if value['view'] == 'matches' and value['gap'] != 'all':
        raise ValueError('gap_filter_requires_gaps_view')
    return value


def cursor_for(generation: str, plan: dict, after: str) -> str:
    """Bind keyset pagination to immutable evidence and the exact query plan."""
    return base64.urlsafe_b64encode(json.dumps([generation, plan, after]).encode()).decode()


def read_cursor(cursor: str | None, generation: str, plan: dict) -> str | None:
    """Reject mismatched plans/generations instead of silently changing pages."""
    if cursor is None:
        return None
    try:
        saved, previous, after = json.loads(base64.b64decode(cursor, altchars=b'-_', validate=True))
        if saved != generation or previous != plan or str(UUID(after)) != after:
            raise ValueError()
        return after
    except (ValueError, TypeError, KeyError):
        raise ValueError('invalid_or_superseded_photo_action_cursor') from None


def snapshot(db) -> tuple[str, dict]:
    """Read the immutable evidence head in the same MVCC snapshot as native facts."""
    row=db.execute('''SELECT s.digest,s.manifest FROM photo_action_queries.head h
        JOIN photo_action_queries.snapshots s ON s.digest=h.digest WHERE h.singleton''').fetchone()
    if not row or row[1]['profile']!=PROFILE:
        raise RuntimeError('photo_action_snapshot_unavailable')
    return row


# Keep aggregation and pagination in SQL. The transport sends saved evidence, not
# a full native result set. Action→actor→face joins always include the same asset.
SQL = r'''
WITH saved AS MATERIALIZED (
 SELECT * FROM photo_action_queries.photos WHERE snapshot=%(generation)s
), scoped AS MATERIALIZED (
 SELECT s.*,a."originalFileName" AS filename,a."fileCreatedAt"::text AS date,
   (encode(a.checksum,'hex')=s.checksum
    AND (s.modified IS NULL OR s.modified=a."fileModifiedAt")
    AND (s.size IS NULL OR s.size=e."fileSizeInByte")) IS TRUE AS source_current
 FROM saved s JOIN asset a ON a.id=s.asset
 LEFT JOIN asset_exif e ON e."assetId"=a.id
 WHERE a."ownerId"=%(owner)s::uuid AND a."libraryId"=%(library)s::uuid
 AND a.type='IMAGE' AND a.visibility='timeline' AND a."deletedAt" IS NULL AND NOT a."isOffline"
), faces AS MATERIALIZED (
 SELECT s.asset,f.id, f."personGroupId" AS person_id,nullif(btrim(p.name),'') AS name,
   ARRAY[f."boundingBoxX1",f."boundingBoxY1",f."boundingBoxX2",f."boundingBoxY2"] AS box,
   ARRAY[f."imageWidth",f."imageHeight"] AS image_size,
   sf.id IS NOT NULL AS saved_face,
   (f."imageWidth">0 AND f."imageHeight">0 AND
    f."boundingBoxX1">=0 AND f."boundingBoxY1">=0 AND
    f."boundingBoxX2"<=f."imageWidth" AND f."boundingBoxY2"<=f."imageHeight" AND
    f."boundingBoxX1"<f."boundingBoxX2" AND f."boundingBoxY1"<f."boundingBoxY2" AND
    abs(f."boundingBoxX1"::float/nullif(f."imageWidth",0)-sf.box[1])<0.00001 AND
    abs(f."boundingBoxY1"::float/nullif(f."imageHeight",0)-sf.box[2])<0.00001 AND
    abs(f."boundingBoxX2"::float/nullif(f."imageWidth",0)-sf.box[3])<0.00001 AND
    abs(f."boundingBoxY2"::float/nullif(f."imageHeight",0)-sf.box[4])<0.00001) IS TRUE AS geometry_current
 FROM scoped s JOIN asset_face f ON f."assetId"=s.asset AND f."ownerId"=%(owner)s::uuid
 LEFT JOIN person p ON p."personGroupId"=f."personGroupId" AND p."ownerId"=f."ownerId" AND NOT p."isHidden"
 LEFT JOIN photo_action_queries.faces sf ON sf.snapshot=%(generation)s AND sf.asset=s.asset AND sf.id=f.id
 WHERE f."deletedAt" IS NULL AND f."isVisible"
 AND (f."personGroupId" IS NULL OR p."personGroupId" IS NOT NULL)
), action_links AS MATERIALIZED (
 SELECT f.asset,f.id AS face,a.id,a.code,a.verb,a.target,a.role,
   t.name AS target_name,t.person_id AS target_person_id,
   (NOT a.unresolved AND (a.target IS NULL OR (t.id IS NOT NULL AND t.geometry_current))) AS link_valid
 FROM faces f JOIN scoped s ON s.asset=f.asset
 JOIN photo_action_queries.actions a ON a.snapshot=%(generation)s AND a.asset=f.asset AND a.face=f.id
 LEFT JOIN faces t ON t.asset=f.asset AND t.id=a.target
 WHERE s.source_current AND s.state!='stale' AND s.media='Photo' AND f.geometry_current
), action_validity AS MATERIALIZED (
 SELECT asset,face,id,bool_and(link_valid) AS explicit FROM action_links GROUP BY asset,face,id
), action_coverage AS MATERIALIZED (
 SELECT asset,face,bool_or(explicit) AS linked,bool_or(NOT explicit) AS unresolved FROM action_validity GROUP BY asset,face
), coverage AS MATERIALIZED (
 SELECT s.asset,s.filename,s.date,s.source_current,s.state,s.reason,s.media,
 count(f.id)::int AS faces,count(f.id) FILTER(WHERE f.name IS NOT NULL)::int AS named_faces,
 count(f.id) FILTER(WHERE ac.linked)::int AS linked_faces,
 count(f.id) FILTER(WHERE f.name IS NOT NULL AND ac.linked)::int AS named_linked_faces,
 count(f.id) FILTER(WHERE f.saved_face AND NOT f.geometry_current)::int AS geometry_changed,
 coalesce(bool_or(ac.unresolved),false) AS unresolved
 FROM scoped s LEFT JOIN faces f ON f.asset=s.asset
 LEFT JOIN action_coverage ac ON ac.asset=f.asset AND ac.face=f.id
 GROUP BY s.asset,s.filename,s.date,s.source_current,s.state,s.reason,s.media
), classified AS MATERIALIZED (
 SELECT c.*,array_remove(ARRAY[
  CASE WHEN NOT source_current THEN 'source_changed' END,
  CASE WHEN faces=0 THEN 'no_native_faces' END,
  CASE WHEN named_faces<faces THEN 'unnamed_face' END,
  CASE WHEN linked_faces<faces THEN 'missing_individual_action' END,
  CASE WHEN unresolved THEN 'unresolved_participants' END,
  CASE WHEN state='stale' OR media!='Photo' OR reason IN ('reader_validation_failed','composite_requires_scoped_query') THEN 'saved_evidence_withheld' END,
  CASE WHEN geometry_changed>0 THEN 'face_geometry_changed' END
 ],NULL) AS gaps FROM coverage c
), selected AS MATERIALIZED (
 SELECT * FROM classified WHERE
 CASE WHEN %(view)s='gaps' THEN cardinality(gaps)>0 AND (%(gap)s='all' OR %(gap)s=ANY(gaps))
 ELSE named_linked_faces>0 AND (%(coverage)s='any' OR (named_linked_faces=faces AND cardinality(gaps)=0)) END
), page AS MATERIALIZED (
 SELECT * FROM selected WHERE %(after)s::uuid IS NULL OR asset>%(after)s::uuid ORDER BY asset LIMIT %(limit)s
), actions AS MATERIALIZED (
 SELECT DISTINCT a.*,v.explicit FROM action_links a JOIN page p ON p.asset=a.asset
 JOIN action_validity v ON (v.asset,v.face,v.id)=(a.asset,a.face,a.id)
)
SELECT jsonb_build_object(
 'counts',jsonb_build_object(
   'saved_scope_photos',(SELECT count(*) FROM saved),
   'current_visible_photos',(SELECT count(*) FROM classified),
   'photos_with_faces',(SELECT count(*) FROM classified WHERE faces>0),
   'photos_with_named_faces',(SELECT count(*) FROM classified WHERE named_faces>0),
   'photos_with_individually_linked_actions',(SELECT count(*) FROM classified WHERE linked_faces>0),
   'photos_with_named_faces_and_actions',(SELECT count(*) FROM classified WHERE named_linked_faces>0),
   'photos_all_faces_named_and_linked',(SELECT count(*) FROM classified WHERE faces>0 AND named_linked_faces=faces AND cardinality(gaps)=0),
   'photos_with_gaps',(SELECT count(*) FROM classified WHERE cardinality(gaps)>0),
   'matching_photos',(SELECT count(*) FROM selected)),
 'gap_counts',(SELECT coalesce(jsonb_object_agg(gap_reason,n),'{}') FROM (
   SELECT gap_reason,count(*) n FROM classified CROSS JOIN LATERAL unnest(gaps) gap_reason GROUP BY gap_reason) g),
 'results',coalesce((SELECT jsonb_agg(jsonb_build_object(
   'asset',p.asset,'filename',p.filename,'date',p.date,
   'immich_url','https://immich.app.home.panderosystems.com/photos/'||p.asset,
   'face_count',p.faces,'named_face_count',p.named_faces,'linked_face_count',p.linked_faces,
   'named_linked_face_count',p.named_linked_faces,'gaps',p.gaps,'saved_reason',p.reason,
   'source_current',p.source_current,'face_action_coverage_complete',p.faces>0 AND cardinality(p.gaps)=0,
   'faces',coalesce((SELECT jsonb_agg(jsonb_build_object('face_id',f.id,'person_id',f.person_id,
     'name',f.name,'box',f.box,'image_size',f.image_size,'geometry_current',f.geometry_current,
     'actions',coalesce((SELECT jsonb_agg(jsonb_build_object('occurrence',x.id,'code',x.code,
       'verb',x.verb,'target_face_id',x.target,'target_name',x.target_name,'role',x.role,
       'explicit',x.explicit) ORDER BY x.id,x.target) FROM actions x WHERE x.asset=f.asset AND x.face=f.id),'[]')) ORDER BY f.id)
     FROM faces f WHERE f.asset=p.asset),'[]')) ORDER BY p.asset) FROM page p),'[]'))
'''


def run(plan: dict, limit: int, cursor: str | None = None) -> dict:
    """Return indexed selection, counts and candidate gaps without queue writes."""
    started = time.perf_counter()
    options(plan)
    with immich_reader() as db, db.transaction():
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db.execute('SET LOCAL jit=off')
        db.execute('SET LOCAL enable_nestloop=off')
        db.execute("SET LOCAL work_mem='64MB'")
        generation,manifest=snapshot(db)
        after = read_cursor(cursor, generation, plan)
        result = db.execute(SQL, dict(generation=generation, owner=manifest['owner'], library=manifest['library'],
                           after=after, limit=limit+1, **plan)).fetchone()[0]
    more = len(result['results']) > limit
    result['results'] = result['results'][:limit]
    result.update(next_cursor=cursor_for(generation, plan, result['results'][-1]['asset']) if more else None,
                  result_count=len(result['results']), bounded_top_k=False, execution_model_calls='none',
                  query_seconds=round(time.perf_counter()-started, 4), snapshot=generation,
                  saved_evidence_cutoff=manifest['cutoff'], source_profile=manifest['source_profile'],
                  authority='saved_private_reader_projection_with_live_immich_checks',
                  canonical_openlabel_verified=False, byte_version_verified=False,
                  queue_dispatch=False, negative_labels=0,
                  scope_note='Counts cover the imported photo reader inventory, not all Immich assets. Gap reasons overlap. Saved predicates are not exhaustive; identity assignments are not independent identity verification.')
    return result
