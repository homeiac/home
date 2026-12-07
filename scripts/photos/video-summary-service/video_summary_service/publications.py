"""Immutable, exact-input consolidated publications; lookup never composes."""
import copy
import hashlib
import json
from pathlib import Path

COMPOSER_VERSION='source-identity-summary-v1-'+hashlib.sha256(b''.join(
    Path(__file__).with_name(name).read_bytes()
    for name in ('publications.py','reader.py','identity_narrative.py','context.py'))).hexdigest()
OUTPUT_FIELDS=('summary','identity_resolved','consolidated_summary','statue_interaction_review','user_context')


def encoded(value: object) -> str:
    """Encode JSON consistently while rejecting non-finite evidence."""
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False,default=str)


def digest(value: object) -> str:
    return hashlib.sha256(encoded(value).encode()).hexdigest()


def inputs(item: dict) -> dict:
    """Normalize SQL sets, preserving ordered coordinates, poses and sequences."""
    value=copy.deepcopy(item)
    for key in (*OUTPUT_FIELDS,'summary_publication'):value.pop(key,None)
    # These SQL aggregates are sets without guaranteed output ordering.
    for key in ('native_action_results','current_specialist_enrichment','completed_publications','completed_gps_backfills'):
        if isinstance(value.get(key),list):value[key].sort(key=encoded)
    for backfill in value.get('backfill_enrichments',[]):
        if isinstance(backfill.get('context'),list):backfill['context'].sort(key=encoded)
    if isinstance(value.get('backfill_enrichments'),list):value['backfill_enrichments'].sort(key=encoded)
    for clip in value.get('clips',[]):clip.pop('identity_resolved',None)
    # This cache's observed column is a synchronization timestamp, while
    # identity_digest/person_id carry its semantic revision (schema inspected).
    for rows in (value.get('native_face_links',[]),value.get('people',{}).get('native_face_links',[])):
        for face in rows or []:
            identity=face.get('current_identity')
            if isinstance(identity,dict):identity.pop('observed',None)
    # Source receipts include evidence times; do not remove them wholesale.
    # Other evidence timestamps remain provenance-bound.
    return value


def input_digest(item: dict) -> str:
    return digest(inputs(item))


def available(item: dict) -> bool:
    """Transient authority failures must never become complete publications."""
    return (item.get('saved_preparation',{}).get('status')=='verified'
        and item.get('immich_saved_context',{}).get('status')=='available'
        and item.get('gps_enrichment',{}).get('status')!='cache_unavailable')


def output(item: dict) -> dict:
    """Save whole-video and all exact child identities as one atomic payload."""
    return {**{key:item.get(key) for key in OUTPUT_FIELDS},'clips':[
        {'run':clip['run'],'window':clip['window'],'receipt_sha256':clip['receipt_sha256'],
         'identity_resolved':clip['identity_resolved']} for clip in item.get('clips',[])]}


def key(item: dict) -> tuple:
    return (item['asset'],COMPOSER_VERSION,input_digest(item))


def read(db, item: dict) -> tuple | None:
    return _read_revision(db,key(item))


def _read_revision(db, revision: tuple) -> tuple | None:
    """Reuse the exact key already derived from this operation's captured input."""
    return db.execute('''SELECT payload,payload_sha256,published_at::text FROM
        video_summary_publications.revisions WHERE asset=%s AND composer_version=%s AND input_sha256=%s''',revision).fetchone()


def apply_saved(db, items: list[dict]) -> None:
    """Apply one exact saved revision, or explicitly withhold composed output."""
    for item in items:
        for clip in item.get('clips',[]):clip.pop('identity_resolved',None)
        revision=key(item)
        row=_read_revision(db,revision) if available(item) else None
        item['summary_publication']={'status':'pending' if available(item) else 'input_unavailable',
            'composer_version':COMPOSER_VERSION,'input_sha256':revision[2]}
        for field in OUTPUT_FIELDS:item[field]=None if field in ('summary','user_context') else {}
        item['consolidated_summary']={'status':item['summary_publication']['status'],'narrative':None}
        if row is None:continue
        payload,sha,published=row
        if digest(payload)!=sha:raise ValueError('saved_summary_payload_digest_mismatch')
        expected=[(c['run'],c['window'],c['receipt_sha256']) for c in item.get('clips',[])]
        actual=[(c['run'],c['window'],c['receipt_sha256']) for c in payload['clips']]
        if expected!=actual:raise ValueError('saved_summary_child_revision_mismatch')
        item.update({field:payload[field] for field in OUTPUT_FIELDS})
        for clip,saved in zip(item.get('clips',[]),payload['clips']):clip['identity_resolved']=saved['identity_resolved']
        item['summary_publication'].update(status='current',payload_sha256=sha,published_at=published,
            capture_consistency='Matched captured pipeline and Immich evidence; cross-database capture is not globally atomic.')


def publish(db, item: dict) -> str:
    """Compose this exact captured input once; immutable conflicts must agree."""
    if not available(item):return 'input_unavailable'
    revision=key(item)
    existing=_read_revision(db,revision)
    if existing:
        if digest(existing[0])!=existing[1]:raise ValueError('saved_summary_payload_digest_mismatch')
        return 'reused'
    from .reader import consolidate
    composed=copy.deepcopy(item)
    consolidate([composed])
    payload=output(composed);sha=digest(payload)
    changed=db.execute('''INSERT INTO video_summary_publications.revisions
        (asset,composer_version,input_sha256,source_sha256,binding_digest,run,summary_receipt_sha256,payload,payload_sha256)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s) ON CONFLICT DO NOTHING RETURNING input_sha256''',
        (*revision,item['source_sha256'],item['binding_digest'],item['run'],item['summary_receipt_sha256'],encoded(payload),sha)).fetchone()
    stored=_read_revision(db,revision)
    if stored is None or stored[1]!=sha or digest(stored[0])!=sha:
        raise ValueError('conflicting_saved_summary_publication')
    return 'published' if changed else 'reused'
