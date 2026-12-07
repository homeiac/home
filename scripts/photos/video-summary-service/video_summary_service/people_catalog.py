"""Composable, read-only person lookup and source-current video selection."""
from collections import Counter
from contextlib import contextmanager
import json
import os
import re
import threading
import time
from pathlib import Path
from uuid import UUID

import psycopg

from .highlights import HighlightError, MAX_FRAMES, MAX_MEDIA_BYTES, media_requests, normalize

MAX_CANDIDATES = 40
SELECTION_SLOT = threading.BoundedSemaphore(1)


def person_ids(value: str) -> list[str]:
    """Accept a small explicit intersection, never infer aliases or identities."""
    ids = [str(UUID(part)) for part in value.split(',')]
    if not 1 <= len(ids) <= 6 or len(set(ids)) != len(ids):
        raise ValueError('one_to_six_distinct_people_required')
    return ids


def immich_reader():
    """Use the existing read-only runtime identity; no host or key fallback."""
    return psycopg.connect(service=os.environ['VIDEO_SUMMARY_IMMICH_SERVICE'],
        connect_timeout=10, autocommit=True, options='-c default_transaction_read_only=on -c statement_timeout=15000')


def resolve(names: str) -> list[dict]:
    """Return exact case-insensitive name matches, exposing ambiguity explicitly."""
    requested = [name.strip() for name in names.split(',')]
    if (not 1 <= len(requested) <= 6 or any(not name or len(name) > 100 for name in requested)
            or len({name.casefold() for name in requested}) != len(requested)):
        raise ValueError('one_to_six_distinct_names_required')
    with immich_reader() as db:
        rows = db.execute('''SELECT DISTINCT "personGroupId"::text,btrim(name) FROM person
            WHERE NOT "isHidden" AND lower(btrim(name))=ANY(%s) ORDER BY 2,1''',
            ([name.lower() for name in requested],)).fetchall()
    return [{'requested_name': name, 'status': 'resolved' if len(matches)==1 else 'ambiguous' if matches else 'not_found',
             'matches': matches} for name in requested
            for matches in [[{'person_id': pid, 'name': label} for pid,label in rows if label.casefold()==name.casefold()]]]


def _candidates(ids: list[str]) -> tuple[list[str], bool]:
    """Intersect current native face assignments through source-bound frame links.

    Original asset membership alone is insufficient for drawing a face box.
    Pipeline linkage only proposes candidates; query_video and normalize recheck
    current sources, saved publication inputs and authoritative frame geometry.
    """
    from .api import read_database
    with discovery_step('current_face_assignments'), immich_reader() as db:
        rows = db.execute('''SELECT DISTINCT f."assetId"::text,f."personGroupId"::text
            FROM asset_face f JOIN asset a ON a.id=f."assetId" AND a."ownerId"=f."ownerId"
            JOIN person p ON p."personGroupId"=f."personGroupId" AND p."ownerId"=a."ownerId"
            WHERE f."personGroupId"=ANY(%s::uuid[]) AND f."deletedAt" IS NULL
              AND f."isVisible" IS TRUE AND NOT p."isHidden" AND a."deletedAt" IS NULL
            ORDER BY 1,2 LIMIT 50001''',(ids,)).fetchall()
    if len(rows)>50000:
        raise ValueError('person_face_catalog_limit')
    if not rows:return [],False
    pairs=json.dumps([{'frame_asset':asset,'person_id':person} for asset,person in rows])
    with discovery_step('retained_frame_candidates'), read_database('20s') as db:
        # Discovery only proposes asset IDs. Do not expand each frame across
        # every historical campaign/source revision here. query_video and
        # normalize below enforce the current source and exact face bindings.
        db.execute('SET LOCAL jit=off')
        matches=db.execute('''WITH requested AS MATERIALIZED (
              SELECT * FROM jsonb_to_recordset(%s::jsonb) AS x(frame_asset uuid,person_id text)
            ), bound AS (
              SELECT DISTINCT f.asset,f.sample_id,r.person_id
              FROM requested r JOIN household_video_native_face_frames f ON f.frame_asset=r.frame_asset
            ) SELECT asset FROM bound GROUP BY asset HAVING count(DISTINCT person_id)=%s
            ORDER BY count(DISTINCT sample_id),asset LIMIT %s''',
            (pairs,len(ids),MAX_CANDIDATES+1)).fetchall()
    return [row[0] for row in matches[:MAX_CANDIDATES]],len(matches)>MAX_CANDIDATES


class CatalogUnavailable(RuntimeError):
    """A bounded candidate query failed before per-video checks could run."""

    def __init__(self, error_type: str, component: str = 'candidate_discovery'):
        super().__init__('candidate_discovery_unavailable')
        self.error_type=error_type
        self.component=component


@contextmanager
def discovery_step(component: str):
    """Expose the failing boundary, without SQL, parameters or exception text."""
    try:yield
    except (OSError,psycopg.Error) as error:
        raise CatalogUnavailable(type(error).__name__,component) from error


def candidates(ids: list[str]) -> tuple[list[str], bool]:
    """Keep candidate discovery failures distinct from individual read failures."""
    try:return _candidates(ids)
    except (OSError,psycopg.Error) as error:
        raise CatalogUnavailable(type(error).__name__) from error


def inspect(item: dict, ids: list[str]) -> dict:
    """Require actual named face boxes and saved narrative, without composing it."""
    if item.get('summary_publication',{}).get('status')!='current':
        raise HighlightError('saved_summary_not_current')
    if len(item.get('native_frames',[]))>MAX_FRAMES:
        raise HighlightError('individual_export_limit')
    clip=normalize(item,'candidate',{}, {})
    frames={pid:sum(any(f['person_id']==pid for f in frame['faces']) for frame in clip['frames']) for pid in ids}
    if not all(frames.values()):raise HighlightError('requested_person_boxes_missing')
    people={p['person_id']:p['name'] for p in item['people']['named_people']}
    narrative=clip['narrative'] or ''
    # A names footer is not an identity-aware scene summary. Require each
    # requested person in the saved core narrative, not merely parallel fields.
    core=item.get('identity_resolved',{}).get('narrative',{}).get('value') or ''
    if any(not people.get(pid) or not re.search(r'(?<!\w)'+re.escape(people[pid])+r'(?!\w)',core)
           or people[pid] not in narrative for pid in ids):
        raise HighlightError('requested_names_missing_from_saved_summary')
    actions=[a for a in clip['named_actions'] if a['person_id'] in ids]
    if any(a['value'] not in narrative for a in actions):
        raise HighlightError('saved_actions_missing_from_narrative')
    original=next((r for r in media_requests(item) if r['kind']=='original'),None)
    if not original:raise HighlightError('original_unavailable')
    if Path(original['path']).suffix.lower() not in ('.mp4','.mov','.m4v'):
        raise HighlightError('unsupported_browser_video_container')
    path=Path(original['path']).resolve(strict=True)
    if not path.is_relative_to('/local-3TB-backup/gphotos/library') or not path.is_file():
        raise HighlightError('original_unavailable')
    size=path.stat().st_size
    if size>64*1024*1024 or len(clip['frames'])>MAX_FRAMES:
        raise HighlightError('individual_export_limit')
    return {'asset':item['asset'],'filename':item['filename'],'immich_url':clip['url'],
            'date':clip['date'],'location':clip['location'],'summary':narrative,
            'people':[{'person_id':pid,'name':people[pid],'face_samples':frames[pid]} for pid in ids],
            'named_actions':[{'person_id':a['person_id'],'name':a['name'],'value':a['value']} for a in actions],
            'saved_samples':len(clip['frames']),'original_bytes':size,
            'face_backfill':item.get('face_backfill',{'status':'unknown'}),
            'publication':item['summary_publication'],'event_key':(clip['date'][:10],clip['location'])}


def select(ids: list[str], limit: int, lookup) -> dict:
    """Rank bounded candidates by named actions, event diversity and face coverage."""
    if type(limit) is not int or not 1<=limit<=6:raise ValueError('limit_must_be_one_to_six')
    assets,truncated=candidates(ids)
    usable=[];excluded=Counter();checked=0;deadline=time.monotonic()+60
    for asset in assets:
        if time.monotonic()>=deadline:
            truncated=True;break
        checked+=1
        try:rows=lookup(asset)
        except (OSError,psycopg.Error):
            excluded['saved_read_unavailable']+=1;continue
        if len(rows)!=1 or rows[0]['asset']!=asset:
            excluded['saved_video_unavailable']+=1;continue
        try:usable.append(inspect(rows[0],ids))
        except (HighlightError,FileNotFoundError) as error:
            excluded[str(error) if isinstance(error,HighlightError) else 'original_unavailable']+=1
    chosen=[];events=set();samples=total=0
    while usable and len(chosen)<limit:
        usable.sort(key=lambda r:(-len({a['person_id'] for a in r['named_actions']}),
            r['event_key'] in events,-min(p['face_samples'] for p in r['people']),r['asset']))
        row=usable.pop(0)
        if samples+row['saved_samples']>MAX_FRAMES or total+row['original_bytes']>MAX_MEDIA_BYTES:
            excluded['combined_export_limit']+=1;continue
        events.add(row.pop('event_key'));chosen.append(row)
        samples+=row['saved_samples'];total+=row['original_bytes']
    return {'api_version':1,'results':chosen,'requested':limit,
            'status':'complete' if len(chosen)==limit else 'insufficient_verified_videos',
            'selection':{'policy':'named-actions-diverse-events-face-coverage-v1',
                'candidates_checked':checked,'candidate_limit':MAX_CANDIDATES,'truncated':truncated,
                'excluded':dict(excluded),'inference_calls':0,'composition_calls':0},
            'next':{'endpoint':'/v1/highlights','params':{'videos':','.join(r['asset'] for r in chosen),'format':'html'}} if chosen else None}
