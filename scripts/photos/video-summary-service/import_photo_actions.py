#!/usr/bin/env python3
"""Promote an existing saved photo query checkpoint; no inference or queue writes.

Reads the action-residual index and its matching face inventory in SQLite read-only
transactions. Imports an immutable derived snapshot after PR review, switching the
head with compare-and-swap. Serving and live native checks remain Kubernetes-only.
"""
import argparse
import base64
from contextlib import closing
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from uuid import UUID

from provision_k8s import HERE, KUB, database, run

PROFILE = 'saved-photo-actions-v1'
ROOT = HERE.parents[2]


def readonly(path: Path):
    """Never create or modify the producer's databases."""
    db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)
    db.execute('PRAGMA query_only=ON')
    db.execute('BEGIN')
    return db


def stamp(path: Path) -> list[int] | None:
    try:
        s = path.stat()
        return [s.st_ino,s.st_size,s.st_mtime_ns]
    except FileNotFoundError:
        return None


def export(index: Path, root: Path) -> tuple[dict, str]:
    """Reuse typed actor relations, with the source projection's correction rules."""
    identity = root/'reader-identity.sqlite3'
    before = stamp(identity)
    with closing(readonly(index)) as db, closing(readonly(identity)) as native:
        meta = {k:json.loads(v) for k,v in db.execute('SELECT key,value FROM meta')}
        if meta['version'] != 'action-residual-reader-v1':
            raise ValueError('unsupported_source_projection')
        if meta['source_stamp']['reader-identity.sqlite3'] != before:
            raise ValueError('projection_identity_changed_run_source_sync')
        scope = native.execute('SELECT owner,library,observed FROM metadata').fetchone()
        if list(scope[:2]) != meta['scope']:
            raise ValueError('source_scope_mismatch')
        # Live access, names and boxes are independently checked at query time.
        # The age of the saved evidence remains visible, never presented as now.
        actors = {}
        for asset,face,person in db.execute('SELECT asset,face,person FROM actors'):
            actors[asset,face] = {'id':str(UUID(face)), 'actions':[]}
        for face,asset,box in native.execute('SELECT face,photo,box FROM faces'):
            if (asset,face) in actors:
                values=json.loads(box)
                if len(values)!=4 or any(type(v) not in (float,int) or not math.isfinite(v) for v in values):
                    raise ValueError('invalid_saved_face_geometry')
                actors[asset,face]['box']=values
        for asset,occurrence,actor,code,verb,target,role,unresolved,origin in db.execute('SELECT * FROM assertions'):
            if (asset,actor) not in actors or (target and (asset,target) not in actors):
                raise ValueError('unbound_saved_actor_or_target')
            if origin!='current_private_reader_projection' or not code or not occurrence or not verb:
                raise ValueError('unsupported_action_authority')
            actors[asset,actor]['actions'].append(dict(id=occurrence,code=code,verb=verb,
                target=str(UUID(target)) if target else None,role=role,unresolved=bool(unresolved)))
        by_asset={}
        for (asset,face),record in actors.items():
            if 'box' not in record:
                raise ValueError('saved_actor_geometry_missing')
            by_asset.setdefault(asset,[]).append(record)
        records=[]
        for asset,checksum,state,reason,media,details in db.execute('''SELECT a.asset,a.version,a.state,a.reason,a.media,v.details
            FROM assets a LEFT JOIN source_versions v USING(asset) ORDER BY a.asset'''):
            version=json.loads(details) if details else {}
            records.append(dict(asset=str(UUID(asset)),checksum=checksum,state=state,reason=reason,media=media,
                modified=version.get('file_modified_at'),size=version.get('size_bytes'),faces=by_asset.get(asset,[])))
        manifest=dict(profile=PROFILE,source_profile=meta['version'],cutoff=meta['cutoff'],
            owner=str(UUID(scope[0])),library=str(UUID(scope[1])),source_projector=meta['projector_sha256'],
            source_planner=meta['planner_sha256'],source_identity_observed=scope[2],photos=len(records),
            face_occurrences=len(actors),assertions=sum(len(f['actions']) for f in actors.values()),
            imported_from='saved_action_residual_reader_projection',exported_at=time.time())
    if stamp(identity)!=before:
        raise ValueError('source_identity_changed_during_export')
    return manifest,json.dumps(records,sort_keys=True,separators=(',',':'),ensure_ascii=False)


def require_merged(pr: int) -> str:
    """Require the exact reviewed schema, importer and provider before a write."""
    state=json.loads(subprocess.check_output(['gh','pr','view',str(pr),'--repo','homeiac/home',
        '--json','state,baseRefName,mergeCommit'],text=True))
    if state['state']!='MERGED' or state['baseRefName']!='master':
        raise ValueError('merged_master_pr_required')
    revision=state['mergeCommit']['oid']
    subprocess.run(['git','fetch','origin',revision],cwd=ROOT,check=True,capture_output=True)
    for path in (Path(__file__).resolve(), HERE/'kubernetes/photo-actions.sql', HERE/'video_summary_service/photo_actions.py'):
        saved=subprocess.check_output(['git','show',revision+':'+path.relative_to(ROOT).as_posix()],cwd=ROOT)
        if saved!=path.read_bytes():
            raise ValueError('operator_differs_from_merged_pr')
    return revision


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--index',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--pr',type=int)
    parser.add_argument('--projector',type=Path,help='Compose the existing read-side sync CLI before export; no inference')
    parser.add_argument('--planner-code',type=Path,help='Existing frozen planner used by that projection')
    parser.add_argument('--inspect',action='store_true',help='Only validate and report aggregate source counts')
    args=parser.parse_args()
    if args.projector:
        if not args.planner_code:
            parser.error('--projector requires the existing --planner-code to preserve routed corrections')
        subprocess.run([os.environ.get('PHOTO_PROJECTOR_PYTHON',sys.executable),str(args.projector),
            'sync','--root',str(args.root),'--index',str(args.index),'--planner-code',str(args.planner_code)],check=True)
    manifest,payload=export(args.index,args.root)
    digest=hashlib.sha256(payload.encode()).hexdigest()
    if args.inspect:
        print(json.dumps({k:v for k,v in manifest.items() if k not in ('owner','library')},indent=2))
        return
    if not args.pr:
        parser.error('--pr is required to publish the derived checkpoint')
    revision=require_merged(args.pr)
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    target=('immich-pilot','deploy/immich-postgres','immich','immich')
    database(*target,'BEGIN;\n'+(HERE/'kubernetes/photo-actions.sql').read_text()+'\nCOMMIT;')
    previous=database(*target,'SELECT digest FROM photo_action_queries.head WHERE singleton;').strip()
    # Only hex digests and base64 literals enter SQL text; private input never becomes SQL.
    for value in (previous,digest):
        if value and (len(value)!=64 or any(c not in '0123456789abcdef' for c in value)):
            raise ValueError('invalid_snapshot_digest')
    literal=lambda value:"convert_from(decode('"+base64.b64encode(value.encode()).decode()+"','base64'),'UTF8')"
    sql="BEGIN; SET LOCAL statement_timeout='60s';\n"
    sql+='INSERT INTO photo_action_queries.snapshots(digest,manifest,payload) VALUES (\''+digest+"',"+literal(json.dumps(manifest))+"::jsonb,"+literal(payload)+') ON CONFLICT(digest) DO NOTHING;\n'
    sql+="""DO $load$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM photo_action_queries.photos WHERE snapshot='"""+digest+"""') THEN
 INSERT INTO photo_action_queries.photos
 SELECT s.digest,p.asset,p.checksum,p.modified,p.size,p.state,p.reason,p.media
 FROM photo_action_queries.snapshots s CROSS JOIN LATERAL jsonb_to_recordset(s.payload::jsonb)
 AS p(asset uuid,checksum text,modified timestamptz,size bigint,state text,reason text,media text)
 WHERE s.digest='"""+digest+"""';
 INSERT INTO photo_action_queries.faces
 SELECT s.digest,p.asset,f.id,f.box
 FROM photo_action_queries.snapshots s CROSS JOIN LATERAL jsonb_to_recordset(s.payload::jsonb)
 AS p(asset uuid,faces jsonb) CROSS JOIN LATERAL jsonb_to_recordset(p.faces) AS f(id uuid,box double precision[])
 WHERE s.digest='"""+digest+"""';
 INSERT INTO photo_action_queries.actions
 SELECT s.digest,p.asset,f.id,a.id,a.code,a.verb,a.target,a.role,a.unresolved
 FROM photo_action_queries.snapshots s CROSS JOIN LATERAL jsonb_to_recordset(s.payload::jsonb)
 AS p(asset uuid,faces jsonb) CROSS JOIN LATERAL jsonb_to_recordset(p.faces) AS f(id uuid,actions jsonb)
 CROSS JOIN LATERAL jsonb_to_recordset(f.actions) AS a(id text,code text,verb text,target uuid,role text,unresolved boolean)
 WHERE s.digest='"""+digest+"""';
 END IF; END $load$;
"""
    if previous:
        sql+="UPDATE photo_action_queries.head SET digest='"+digest+"' WHERE singleton AND digest='"+previous+"';\n"
    else:
        sql+="INSERT INTO photo_action_queries.head VALUES(true,'"+digest+"') ON CONFLICT DO NOTHING;\n"
    sql+="DO $$ BEGIN IF NOT EXISTS(SELECT 1 FROM photo_action_queries.head WHERE digest='"+digest+"') THEN RAISE EXCEPTION 'snapshot_revision_conflict'; END IF; END $$; COMMIT;\n"
    # Bound the larger one-time checkpoint transfer separately from ordinary reads.
    run(KUB+['exec','-i','-n','immich-pilot','deploy/immich-postgres','--','psql','-XqAt',
        '-v','ON_ERROR_STOP=1','-U','immich','-d','immich'],sql,timeout=180)
    database(*target,'ANALYZE photo_action_queries.photos; ANALYZE photo_action_queries.faces; ANALYZE photo_action_queries.actions;')
    check=json.loads(database(*target,"""SELECT json_build_object(
        'photos',(SELECT count(*) FROM photo_action_queries.photos WHERE snapshot='"""+digest+"""'),
        'faces',(SELECT count(*) FROM photo_action_queries.faces WHERE snapshot='"""+digest+"""'),
        'actions',(SELECT count(*) FROM photo_action_queries.actions WHERE snapshot='"""+digest+"""'),
        'reader_select',has_table_privilege('video_summary_reader','photo_action_queries.actions','SELECT'),
        'reader_write',has_table_privilege('video_summary_reader','photo_action_queries.actions','INSERT'));
    """))
    if check!=dict(photos=manifest['photos'],faces=manifest['face_occurrences'],actions=manifest['assertions'],reader_select=True,reader_write=False):
        raise ValueError('photo_action_import_readback_failed')
    print(json.dumps(dict(snapshot=digest,merged_revision=revision,photos=manifest['photos'],
        face_occurrences=manifest['face_occurrences'],assertions=manifest['assertions'],model_calls=0,queue_writes=0)))


if __name__=='__main__':
    main()
