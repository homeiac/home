"""Typed links into the existing video/result index, with one commit per operation.

The finite adapter normalizes already saved outputs. It makes no inference calls.
The repository also accepts prepared writes from a trusted server-owned job.
"""
from contextlib import nullcontext
import copy
from fractions import Fraction
import hashlib
import json
import math
import time
from typing import Any
from uuid import UUID, uuid5

SCHEMA = 'household_video_action_evaluation'
NS = UUID('573cbe53-1c7d-47dd-a3e5-15c6db8fbc40')


def encoded(value: Any) -> bytes:
    """Encode the request, including links, for stable operation identity."""
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def identifier(kind: str, value: Any) -> str:
    return str(uuid5(NS, kind + ':' + digest(value)))


def chunk(version: str, video: str, scope: dict, profile: str, sampling: str) -> dict:
    """Use exact saved decimal-second bounds, not invented native frame duration.

Canonical shared rational denominator makes equivalent bounds identical. A
single retained sample remains a point, never an invented duration/event.
"""
    start, end = (Fraction(str(scope[k])) for k in ('start', 'end'))
    if start < 0 or end < start:
        raise ValueError('invalid_chunk_bounds')
    denominator = math.lcm(start.denominator, end.denominator)
    bounds = [int(start * denominator), int(end * denominator), 1, denominator]
    key = [version, profile, sampling, bounds]
    return {'chunk_id': identifier('chunk', key), 'video_id': video, 'version_id': version,
            'profile': profile, 'sampling_revision': sampling,
            'start_tick': bounds[0], 'end_tick': bounds[1],
            'time_base_num': 1, 'time_base_den': denominator,
            'extent_kind': 'sample_point' if start == end else 'closed_sample_range'}


def prepare(request: dict, generic: dict, stage: dict, context_input: dict) -> dict:
    """Bind saved generic/stage results to authoritative owner and scope IDs once."""
    raw = generic['result']
    identity = {k: raw[k] for k in ('asset', 'source_sha256', 'binding_digest')}
    if identity['asset'] != request['video_id']:
        raise ValueError('requested_video_mismatch')
    if any(stage['result'][k] != v or context_input[k] != v for k, v in identity.items()):
        raise ValueError('parent_video_version_mismatch')
    if stage['result']['generic']['run'] != request['generic_run']:
        raise ValueError('stage_generic_dependency')
    if stage['result']['generic']['original_sha256'] != generic['receipt_sha256']:
        raise ValueError('stage_generic_revision')
    scopes = context_input['scopes']
    scope_keys = lambda rows: [(s.get('id', s.get('scope')), s['start'], s['end']) for s in rows]
    if scope_keys(scopes) != scope_keys(raw['scopes']) or scope_keys(scopes) != scope_keys(stage['result']['decisions']):
        raise ValueError('parent_scope_mismatch')
    video = identity['asset']
    version = identifier('version', identity)
    # Profile includes the producing packet's sampling contract, not a display label.
    sampling = context_input['native_input_sha256']
    profile = 'generic-v3/retained-baseline-windows-and-cuts/closed-witness-bounds'
    chunks = [chunk(version, video, s, profile, sampling) for s in scopes if s['id'] != 'video']
    by_scope = dict(zip([s['id'] for s in scopes if s['id'] != 'video'], chunks))
    contexts = []
    def context(kind: str, record: str, value: Any, authority: str, sample: str | None = None) -> None:
        contexts.append({'context_id': identifier('context', [version, kind, record, digest(value)]),
                         'video_id': video, 'version_id': version, 'kind': kind,
                         'authority': authority, 'source_record_id': record,
                         'value_digest': digest(value), 'reference': value, 'native_sample': sample,
                         'specialist_digest': record if kind == 'specialist_result' else None})
    for panel in context_input['panels']:
        sample = panel['sample']
        context('saved_frame', sample['id'], sample, 'native retained frame', sample['id'])
    for kind, value in [('existing_context', raw['context']), ('native_face_candidates', raw['native_face_links']),
                        ('previous_ingest', context_input['previous_ingest']),
                        ('transcript_segments', context_input.get('audio_segments', [])),
                        ('tracks', context_input['track_map']), ('tracking_profile', context_input['tracking'])]:
        context(kind, request['generic_run'] + '/' + kind, value,
                'saved generic input; inherited authority and uncertainty retained')
    for saved in context_input['specialist_enrichment']['results'].get('reviewed_current', []) if isinstance(context_input['specialist_enrichment']['results'], dict) else []:
        if any(saved[k] != v for k, v in identity.items()):
            raise ValueError('specialist_owner')
        context('specialist_result', saved['digest'], saved,
                'existing reviewed specialist result; sampled candidates only')
    parents = [dict(run=request['generic_run'], model='luna_generic_rough_v1', window_id='video-and-chunks',
                    receipt_sha256=generic['receipt_sha256'])]
    if request.get('stage_run'):
        parents.append(dict(run=request['stage_run'], model='general_context_decision_specific_v1', window_id='video-and-clips',
                            receipt_sha256=stage['receipt_sha256']))
    results = []
    common = {k: v for k, v in raw.items() if k != 'scopes'}
    for scope, decision in zip(raw['scopes'], stage['result']['decisions']):
        cid = by_scope[scope['id']]['chunk_id'] if scope['id'] != 'video' else None
        window = cid or 'video'
        witnesses = set(next(s for s in scopes if s['id'] == scope['id'])['frame_indices'])
        linked = [c['context_id'] for c in contexts if c['kind'] != 'saved_frame'
                  or c['reference']['frame_index'] in witnesses]
        results.append({'model': 'linked_generic_v1', 'window_id': window, 'chunk_id': cid,
                        'scope_kind': 'chunk' if cid else 'video', 'value': {'scope': scope, 'shared': common,
                        'review_annotations': [a for a in generic['manifest'].get('review_annotations', []) if a['scope'] == scope['id']]},
                        'contexts': linked, 'parents': [parents[0]]})
        for annotation in results[-1]['value']['review_annotations']:
            actor = next(a for a in scope['actors'] if a['track'] == annotation['track'])
            if actor[annotation['field']]['value'] != annotation['value']:
                raise ValueError('review_claim_binding')
        results.append({'model': 'linked_specific_decision_v1', 'window_id': window, 'chunk_id': cid,
                        'scope_kind': 'chunk' if cid else 'video',
                        'value': {'decision': decision, 'specific_enrichment': [s for s in stage['result']['specific_enrichment'] if s['scope'] == scope['id']],
                                  'generic_preserved': True},
                        'contexts': linked, 'parents': parents[1:] + [{'run': request['operation_id'], 'model': 'linked_generic_v1', 'window_id': window}]})
    return {'run': request['operation_id'], 'video_id': video, 'version_id': version,
            'source_sha256': identity['source_sha256'], 'binding_digest': identity['binding_digest'],
            'parents': parents, 'chunks': chunks, 'contexts': contexts, 'results': results,
            'schema': 'linked-enrichment-v1', 'new_model_calls': 0, 'scale': False}


class Repository:
    """One persistent psycopg connection; transactions remain server-owned."""
    def __init__(self, connection: Any, tracer: Any = None):
        self.db = connection
        self.tracer = tracer

    def span(self, name: str):
        return self.tracer.start_as_current_span(name) if self.tracer else nullcontext()

    def lookup(self, run: str) -> dict | None:
        """Recovery only. An absent row is not proof that a rival commit failed."""
        row = self.db.execute(f'SELECT request_digest,receipt FROM {SCHEMA}.enrichment_runs WHERE run=%s', (run,)).fetchone()
        return {'request_digest': row[0], 'receipt': row[1]} if row else None

    def publish(self, prepared: dict) -> dict:
        """Commit all typed results/links atomically; select only on conflict."""
        from psycopg.types.json import Jsonb
        p = prepared
        run, video, version = p['run'], p['video_id'], p['version_id']
        sha = digest(p)
        receipt = {'run': run, 'video_id': video, 'version_id': version, 'request_digest': sha,
                   'results': len(p['results']), 'chunks': len(p['chunks']),
                   'scopes': p.get('scopes', len(p['results']) // 2),
                   'publication_state': 'saved', 'new_model_calls': p.get('new_model_calls', 0),
                   'scale': p.get('scale', False)}
        with self.span('database.transaction_and_commit'), self.db.transaction(), self.db.pipeline():
            self.db.execute("SET LOCAL lock_timeout='3s'")
            # Serialize identical operation IDs with the existing PK. A concurrent
            # uncommitted operation waits here; absent lookup does not mint a new ID.
            inserted = self.db.execute(f'INSERT INTO {SCHEMA}.model_runs(run,manifest) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING run',
                                      (run, Jsonb({'schema': p['schema'], 'request_digest': sha}))).fetchone()
            if not inserted:
                prior = self.lookup(run)
                if prior is None or prior['request_digest'] != sha:
                    raise ValueError('operation_content_conflict')
                return prior['receipt']
            current = self.db.execute('SELECT n.source_version,b.binding_digest FROM household_video_index.partition_data n JOIN household_video_index.provenance_data b USING(asset) WHERE n.asset=%s FOR SHARE OF n,b', (video,)).fetchone()
            if current != (p['source_sha256'], p['binding_digest']):
                raise ValueError('source_changed')
            self.db.execute(f'INSERT INTO {SCHEMA}.video_versions VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING', (version, video, *current))
            self.db.execute(f'INSERT INTO {SCHEMA}.enrichment_runs(run,video_id,version_id,request_digest,receipt) VALUES(%s,%s,%s,%s,%s)', (run, video, version, sha, Jsonb(receipt)))
            # Register only exact known legacy parents; never infer owners of others.
            for parent in p['parents']:
                row = self.db.execute(f'SELECT result,receipt_sha256 FROM {SCHEMA}.model_results WHERE run=%s AND model=%s AND window_id=%s', (parent['run'], parent['model'], parent['window_id'])).fetchone()
                if row is None or row[1] != parent['receipt_sha256'] or any(row[0][k] != p[v] for k, v in [('asset','video_id'), ('source_sha256','source_sha256'), ('binding_digest','binding_digest')]):
                    raise ValueError('legacy_parent_owner')
                self.db.execute(f'INSERT INTO {SCHEMA}.enrichment_runs(run,video_id,version_id,request_digest,receipt) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING', (parent['run'], video, version, parent['receipt_sha256'], Jsonb({'legacy': True})))
                self.db.execute(f'INSERT INTO {SCHEMA}.enrichment_result_keys VALUES(%s,%s,%s,%s,%s,NULL,\'legacy_bundle\') ON CONFLICT DO NOTHING', (parent['run'], parent['model'], parent['window_id'], video, version))
            for c in p['chunks']:
                self.db.execute(f'INSERT INTO {SCHEMA}.video_chunks VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING', tuple(c[k] for k in ('chunk_id','video_id','version_id','profile','sampling_revision','start_tick','end_tick','time_base_num','time_base_den','extent_kind')))
            for c in p['contexts']:
                if c['specialist_digest']:
                    owner = self.db.execute(f'SELECT asset,source_sha256,binding_digest FROM {SCHEMA}.rough_visibility_results WHERE digest=%s', (c['specialist_digest'],)).fetchone()
                    if owner != (video,p['source_sha256'],p['binding_digest']):
                        raise ValueError('specialist_owner')
                self.db.execute(f'INSERT INTO {SCHEMA}.context_references VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING', tuple(c[k] for k in ('context_id','video_id','version_id','kind','authority','source_record_id','value_digest')) + (Jsonb(c['reference']), c['native_sample'], c['specialist_digest']))
            for r in p['results']:
                key = (run, r['model'], r['window_id'])
                self.db.execute(f'INSERT INTO {SCHEMA}.model_results VALUES(%s,%s,%s,%s,%s)', key + (Jsonb(r['value']), digest(r['value'])))
                self.db.execute(f'INSERT INTO {SCHEMA}.enrichment_result_keys VALUES(%s,%s,%s,%s,%s,%s,%s)', key + (video, version, r['chunk_id'], r['scope_kind']))
                for context_id in r['contexts']:
                    self.db.execute(f'INSERT INTO {SCHEMA}.result_context VALUES(%s,%s,%s,%s,%s,%s)', key + (video, version, context_id))
                for parent in r['parents']:
                    self.db.execute(f'INSERT INTO {SCHEMA}.result_dependencies VALUES(%s,%s,%s,%s,%s,%s,%s,%s)', key + (video, version, parent['run'], parent['model'], parent['window_id']))
        return receipt  # No readback, files, hashes or recomputation after COMMIT.

    def read(self, run: str) -> dict:
        """Normal query is one DB query; media/receipt files are never opened."""
        with self.span('database.query'):
            rows = self.db.execute(f'''SELECT k.video_id,k.version_id::text,k.chunk_id::text,k.scope_kind,
                 r.model,r.window_id,r.result,r.receipt_sha256,
                 (n.source_version=v.source_sha256 AND b.binding_digest=v.binding_digest) current_source
                 FROM {SCHEMA}.enrichment_result_keys k
                 JOIN {SCHEMA}.model_results r USING(run,model,window_id)
                 JOIN {SCHEMA}.video_versions v ON v.version_id=k.version_id
                 LEFT JOIN household_video_index.partition_data n ON n.asset=k.video_id
                 LEFT JOIN household_video_index.provenance_data b ON b.asset=k.video_id
                 WHERE k.run=%s ORDER BY r.model,r.window_id''', (run,)).fetchall()
        results = [dict(zip(('video_id','version_id','chunk_id','scope_kind','model','window_id','raw_result','receipt_sha256','source_current'), row)) for row in rows]
        for result in results:
            usable = copy.deepcopy(result['raw_result'])
            for annotation in usable.get('review_annotations', []):
                actor = next(a for a in usable['scope']['actors'] if a['track'] == annotation['track'])
                claim = actor[annotation['field']]
                claim.update(usable_confidence=None, review_disposition=annotation['disposition'], review_reason=annotation['reason'])
            result['usable_result'] = usable
        return {'run': run, 'results': results}
