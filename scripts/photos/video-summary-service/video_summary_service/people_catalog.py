"""Composable, read-only person lookup and source-current video selection."""
from contextlib import contextmanager
import json
import base64
import hashlib
import os
import re
import threading
import time
from pathlib import Path
from uuid import UUID,uuid4

import psycopg

from .highlights import HighlightError, MAX_FRAMES, MAX_MEDIA_BYTES, media_requests, normalize

MAX_PAGE_SIZE = 6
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


def _candidates(ids: list[str], limit: int, offset: int, seed: str) -> tuple[list[str], int]:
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
    if not rows:return [],0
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
            ), matching AS MATERIALIZED (
              SELECT asset FROM bound GROUP BY asset HAVING count(DISTINCT person_id)=%s
            ), page AS (
              SELECT asset,md5(asset || %s) AS ordering FROM matching
              ORDER BY ordering,asset LIMIT %s OFFSET %s
            ) SELECT (SELECT count(*) FROM matching),
                coalesce((SELECT jsonb_agg(asset ORDER BY ordering,asset) FROM page),'[]'::jsonb)''',
            (pairs,len(ids),seed,limit,offset)).fetchone()
    return matches[1],matches[0]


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


def candidates(ids: list[str], limit: int, offset: int, seed: str) -> tuple[list[str], int]:
    """Keep candidate discovery failures distinct from individual read failures."""
    try:return _candidates(ids,limit,offset,seed)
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


def page_cursor(ids: list[str], offset: int, seed: str) -> str:
    """Opaque, deterministic page position bound to the requested people set."""
    key=hashlib.sha256(','.join(sorted(ids)).encode()).hexdigest()
    return base64.urlsafe_b64encode(json.dumps({'offset':offset,'seed':seed,'people':key}).encode()).decode()


def read_cursor(ids: list[str], cursor: str | None) -> tuple[int,str]:
    """Reject malformed/reused-for-other-people cursors before any database work."""
    if cursor is None:return 0,uuid4().hex
    try:
        if not isinstance(cursor,str) or len(cursor)>1024:raise ValueError()
        value=json.loads(base64.b64decode(cursor,altchars=b'-_',validate=True))
        if (set(value)!={'offset','seed','people'} or type(value['offset']) is not int
                or not 0<=value['offset']<=100000 or not isinstance(value['seed'],str)
                or not re.fullmatch('[0-9a-f]{32}',value['seed'])
                or value['people']!=hashlib.sha256(','.join(sorted(ids)).encode()).hexdigest()):raise ValueError()
        return value['offset'],value['seed']
    except (ValueError,TypeError,KeyError):raise ValueError('invalid_people_cursor') from None


def select(ids: list[str], limit: int, lookup, cursor: str | None = None,
           count_only: bool = False, frame_budget: int = MAX_FRAMES,
           byte_budget: int = MAX_MEDIA_BYTES) -> dict:
    """Count all matching candidates, but read saved evidence only for this page."""
    if type(limit) is not int or not 1<=limit<=MAX_PAGE_SIZE:raise ValueError('invalid_page_size')
    if (type(frame_budget) is not int or not 0<=frame_budget<=MAX_FRAMES
            or type(byte_budget) is not int or not 0<=byte_budget<=MAX_MEDIA_BYTES):raise ValueError('invalid_export_budget')
    offset,seed=read_cursor(ids,cursor)
    assets,total=candidates(ids,0 if count_only else limit,offset,seed)
    chosen=[];excluded=[];checked=0;deadline=time.monotonic()+60
    for asset in assets:
        if time.monotonic()>=deadline:break
        checked+=1
        reason=None;component='saved_video_read';item={}
        try:
            rows=lookup(asset)
            if len(rows)!=1 or rows[0]['asset']!=asset:
                reason='saved_video_unavailable'
            else:
                item=rows[0];component='highlight_projection';row=inspect(item,ids)
                if row['saved_samples']>frame_budget or row['original_bytes']>byte_budget:
                    reason='combined_export_limit'
                elif (row['saved_samples']>frame_budget//(limit-len(chosen))
                        or row['original_bytes']>byte_budget//(limit-len(chosen))):
                    reason='requested_collection_budget_share'
                else:
                    row.pop('event_key',None);chosen.append(row)
                    frame_budget-=row['saved_samples'];byte_budget-=row['original_bytes']
        except (OSError,psycopg.Error):reason='saved_read_unavailable'
        except HighlightError as error:reason=str(error)
        except (KeyError,TypeError) as error:
            reason='evidence_projection_error'
            field=error.args[0] if isinstance(error,KeyError) and error.args and isinstance(error.args[0],str) and re.fullmatch('[a-zA-Z_]{1,60}',error.args[0]) else None
            excluded.append({'asset':asset,'reason':reason,'component':component,'missing_field':field,
                             'face_backfill':item.get('face_backfill',{'status':'unknown'})})
            continue
        if reason:excluded.append({'asset':asset,'reason':reason,'component':component,
                                   'face_backfill':item.get('face_backfill',{'status':'unknown'})})
    next_offset=offset+checked
    next_cursor=page_cursor(ids,next_offset,seed) if next_offset<total else None
    return {'api_version':1,'results':chosen,'requested':limit,'returned':len(chosen),
            'total_count':total,'count_scope':'matching_frame_identity_candidates_before_saved_summary_validation',
            'next_cursor':next_cursor,'offset':offset,
            'status':'counted' if count_only else 'page_complete' if checked==len(assets) else 'page_partial',
            'selection':{'policy':'random-pages-current-names-and-face-boxes-v1','candidates_checked':checked,
                'candidate_limit':limit,'truncated':next_cursor is not None,'excluded':excluded,
                'inference_calls':0,'composition_calls':0},
            'remaining_budget':{'frames':frame_budget,'bytes':byte_budget},
            'next':{'endpoint':'/v1/highlights','params':{'videos':','.join(r['asset'] for r in chosen),'format':'html'}} if chosen else None}
