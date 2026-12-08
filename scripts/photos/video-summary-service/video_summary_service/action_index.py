"""Incremental saved-evidence query projection; deliberately separate from reads.

Native rows are immutable evidence inputs for this worker. Updates use the old
receipt/observation as an optimistic compare-and-swap. A concurrent source change
cannot be promoted as current: the API independently matches source row versions.
"""
import json
import logging
import time
from .publisher import writer
from .publications import COMPOSER_VERSION

BATCH_SIZE = 4096
PROJECTION_LOCK = 741902651
LOGGER = logging.getLogger(__name__)

FRAMES = r'''
WITH changed AS MATERIALIZED (
 SELECT r.asset,r.source_version,r.sample_id,r.receipt_sha256,r.observed,old.receipt_sha256 AS previous_receipt,old.observed AS previous_observed
 FROM public.household_video_native_face_frames r LEFT JOIN video_action_queries.frame_facts old USING(asset,source_version,sample_id)
 WHERE old.receipt_sha256 IS DISTINCT FROM r.receipt_sha256 OR old.observed IS DISTINCT FROM r.observed
 ORDER BY r.asset,r.source_version LIMIT 4096
)
INSERT INTO video_action_queries.frame_facts AS target
SELECT r.asset,r.source_version,r.sample_id,r.frame_asset,r.receipt_sha256,r.observed,
 p.source_sha256,p.binding_digest,s.id,s.source_sha256,s.sha256,s.pts,s.time_base,s.origin_pts,s.geometry->'output',
 (p.native->>'state'='detected' AND (p.recognition->'complete'='true'::jsonb OR
  (jsonb_typeof(p.native->'faces')='array' AND NOT EXISTS(
    SELECT 1 FROM jsonb_array_elements(CASE WHEN jsonb_typeof(p.native->'faces')='array' THEN p.native->'faces' ELSE '[]'::jsonb END) face
    WHERE nullif(face->>'person_id','') IS NULL)))) IS TRUE,
 old.previous_receipt,old.previous_observed
FROM changed old JOIN public.household_video_native_face_frames r USING(asset,source_version,sample_id,receipt_sha256,observed)
CROSS JOIN LATERAL jsonb_to_record(CASE WHEN jsonb_typeof(r.evidence)='object' THEN r.evidence ELSE '{}'::jsonb END)
 AS p(source_sha256 text,binding_digest text,sample jsonb,native jsonb,recognition jsonb)
CROSS JOIN LATERAL jsonb_to_record(CASE WHEN jsonb_typeof(p.sample)='object' THEN p.sample ELSE '{}'::jsonb END)
 AS s(id text,source_sha256 text,sha256 text,pts text,time_base text,origin_pts text,geometry jsonb)
ON CONFLICT(asset,source_version,sample_id) DO UPDATE SET
 frame_asset=excluded.frame_asset,receipt_sha256=excluded.receipt_sha256,observed=excluded.observed,
 source_sha256=excluded.source_sha256,binding_digest=excluded.binding_digest,record_sample=excluded.record_sample,
 sample_source=excluded.sample_source,frame_digest=excluded.frame_digest,pts=excluded.pts,
 time_base=excluded.time_base,origin_pts=excluded.origin_pts,extent=excluded.extent,frame_complete=excluded.frame_complete,
 previous_receipt=excluded.previous_receipt,previous_observed=excluded.previous_observed
WHERE target.receipt_sha256=excluded.previous_receipt AND target.observed=excluded.previous_observed
'''
FACES = r'''
WITH changed AS MATERIALIZED (
 SELECT r.asset,r.source_version,r.face_id,r.frame_asset,r.receipt_sha256,r.observed,old.receipt_sha256 AS previous_receipt,old.observed AS previous_observed
 FROM public.household_video_native_faces r LEFT JOIN video_action_queries.face_facts old USING(asset,source_version,face_id,frame_asset)
 WHERE old.receipt_sha256 IS DISTINCT FROM r.receipt_sha256 OR old.observed IS DISTINCT FROM r.observed
 ORDER BY r.asset,r.source_version LIMIT 4096
)
INSERT INTO video_action_queries.face_facts AS target
SELECT r.asset,r.source_version,r.face_id,r.frame_asset,r.receipt_sha256,r.observed,
 p.source_sha256,p.sample_id,p.frame_sha256,p.person_id,p.geometry_status,p.box,p.native_image_extent,
 old.previous_receipt,old.previous_observed
FROM changed old JOIN public.household_video_native_faces r USING(asset,source_version,face_id,frame_asset,receipt_sha256,observed)
CROSS JOIN LATERAL jsonb_to_record(CASE WHEN jsonb_typeof(r.evidence)='object' THEN r.evidence ELSE '{}'::jsonb END)
 AS p(source_sha256 text,sample_id text,frame_sha256 text,person_id text,geometry_status text,box jsonb,native_image_extent jsonb)
ON CONFLICT(asset,source_version,face_id,frame_asset) DO UPDATE SET
 receipt_sha256=excluded.receipt_sha256,observed=excluded.observed,source_sha256=excluded.source_sha256,
 sample_id=excluded.sample_id,frame_sha256=excluded.frame_sha256,person_id=excluded.person_id,
 geometry_status=excluded.geometry_status,box=excluded.box,image_size=excluded.image_size,
 previous_receipt=excluded.previous_receipt,previous_observed=excluded.previous_observed
WHERE target.receipt_sha256=excluded.previous_receipt AND target.observed=excluded.previous_observed
'''
PUBLICATIONS = r'''
INSERT INTO video_action_queries.publication_actions
SELECT p.asset,p.composer_version,p.input_sha256,p.payload_sha256,
 CASE WHEN jsonb_typeof(p.payload#>'{identity_resolved,narrative,actor_actions}')='array'
 THEN p.payload#>'{identity_resolved,narrative,actor_actions}' ELSE '[]'::jsonb END
FROM video_summary_publications.revisions p
LEFT JOIN video_action_queries.publication_actions old USING(asset,composer_version,input_sha256)
WHERE p.composer_version=%s AND old.asset IS NULL
LIMIT 4096
ON CONFLICT DO NOTHING
'''


def refresh(db) -> dict:
    """Project changed rows only; never rewrite raw evidence or compose prose."""
    result={}
    for name,sql,params in [('frames',FRAMES,None),('faces',FACES,None),('publications',PUBLICATIONS,(COMPOSER_VERSION,))]:
        with db.transaction():
            db.execute("SET LOCAL statement_timeout='15s'; SET LOCAL lock_timeout='1s'; SET LOCAL jit=off; SET LOCAL work_mem='16MB'; SET LOCAL max_parallel_workers_per_gather=0")
            result[name]=db.execute(sql,params).rowcount
        if result[name]:
            table={'frames':'frame_facts','faces':'face_facts','publications':'publication_actions'}[name]
            db.execute('ANALYZE video_action_queries.'+table)
    refresh_coverage(db,complete=all(n<BATCH_SIZE for n in result.values()))
    return result


def refresh_coverage(db, *, complete: bool) -> None:
    """Publish small coverage totals atomically; concurrent reads keep the old view."""
    with db.transaction():
        db.execute("SET LOCAL statement_timeout='15s'; SET LOCAL lock_timeout='1s'; SET LOCAL jit=off; SET LOCAL work_mem='16MB'; SET LOCAL max_parallel_workers_per_gather=0")
        # Correlated sample/source equality is underestimated: avoid repeated scans.
        db.execute('SET LOCAL enable_nestloop=off')
        observed=db.execute('SELECT clock_timestamp()').fetchone()[0]
        for name in ('face_coverage','frame_coverage','retained_coverage'):
            populated=db.execute("SELECT ispopulated FROM pg_matviews WHERE schemaname='video_action_queries' AND matviewname=%s",(name,)).fetchone()[0]
            started=time.monotonic()
            LOGGER.info(json.dumps(dict(event='coverage_refresh_started',view=name)))
            db.execute('REFRESH MATERIALIZED VIEW '+('CONCURRENTLY ' if populated else '')+'video_action_queries.'+name)
            LOGGER.info(json.dumps(dict(event='coverage_refresh_finished',view=name,seconds=round(time.monotonic()-started,3))))
        db.execute("INSERT INTO video_action_queries.coverage_checkpoint VALUES(true,%s,%s) ON CONFLICT(singleton) DO UPDATE SET checked_at=excluded.checked_at,complete=excluded.complete",(observed,complete))


def main() -> None:
    logging.basicConfig(level=logging.INFO,format='%(message)s')
    started=time.monotonic()
    with writer() as db:
        if not db.execute('SELECT pg_try_advisory_lock(%s)',(PROJECTION_LOCK,)).fetchone()[0]:
            print(json.dumps(dict(event='saved_action_index_busy')))
            return
        try:
            counts=refresh(db)
        finally:
            db.execute('SELECT pg_advisory_unlock(%s)',(PROJECTION_LOCK,))
    print(json.dumps(dict(event='saved_action_index_refreshed',changed=counts,seconds=round(time.monotonic()-started,3),
                         model_calls=0,queue_writes=0)))


if __name__=='__main__':main()
