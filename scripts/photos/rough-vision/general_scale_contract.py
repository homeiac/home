"""Scope and publication adapters for independently scheduled generic chunks.

The server validates the prepared video packet once. Each request inherits an
exact subset of it; raw model text never chooses code, owners, or dependencies.
"""
from collections import Counter
import copy
from typing import Any

from enrichment_repository import digest, identifier, prepare
from enrichment_stages import project as stage_project
from general_contract import project as generic_project
from rollout_contract import digest as input_digest

IDENTITY = ('asset', 'source_version', 'source_sha256', 'binding_digest')


def bind_indexed_frames(prepared: dict, unindexed: set[str]) -> None:
    """Keep exact retained samples but link only frames present in the native index."""
    replacements = {}
    for context in prepared['contexts']:
        if context['kind'] != 'saved_frame' or context['native_sample'] not in unindexed:
            continue
        kind = 'retained_frame_without_index_link'
        old = context['context_id']
        new = identifier('context', [context['version_id'], kind, context['source_record_id'],
                                     context['value_digest']])
        context.update(context_id=new, kind=kind, native_sample=None,
                       authority='source-bound retained frame; sample absent from native frame index')
        replacements[old] = new
    for result in prepared['results']:
        result['contexts'] = [replacements.get(key, key) for key in result['contexts']]


def scoped_input(parent: dict, scope_id: str, children: list | None = None, *,
                 incremental: bool = False) -> dict:
    """Retain only supplied witnesses/actors/audio for one independently owned unit."""
    matches = [s for s in parent['scopes'] if s['id'] == scope_id]
    if len(matches) != 1:
        raise ValueError('scope_not_in_parent')
    scope = copy.deepcopy(matches[0])
    audio_windows = [scope]
    if incremental and scope_id == 'video' and children and any(c['status'] == 'pending' for c in children):
        completed = {c['scope'] for c in children if c['status'] == 'complete'}
        audio_windows = [chunk for chunk in parent['scopes'] if chunk['id'] in completed]
        scope['frame_indices'] = sorted({index for chunk in audio_windows for index in chunk['frame_indices']})
        scope['retained_frame_indices'] = sorted({index for chunk in audio_windows
            for index in chunk.get('retained_frame_indices', chunk['frame_indices'])})
    frames = set(scope['frame_indices'])
    value = copy.deepcopy(parent)
    value['scopes'] = [scope]
    value['panels'] = [p for p in value['panels'] if p['frame_index'] in frames]
    if {p['frame_index'] for p in value['panels']} != frames:
        raise ValueError('missing_scope_witness')
    tracks = {r['track'] for p in value['panels'] for r in p['observations']}
    value['track_map'] = {k:v for k,v in value['track_map'].items() if k in tracks}
    retained = set(scope.get('retained_frame_indices', scope['frame_indices']))
    value['face_links'] = [f for f in value['face_links'] if f['frame_index'] in retained
                           or (scope_id == 'video' and f.get('evidence_scope') in
                               ('retained_frame', 'original_video'))]
    value['audio_segments'] = [s for s in value.get('audio_segments', [])
                               if any(s['start'] <= window['end'] and s['end'] >= window['start']
                                      for window in audio_windows)]
    # The worker renders this exact panel subset. Original whole-packet images
    # cannot be used as chunk images because they may contain other chunks.
    value['images'] = []
    value['parent_input_digest'] = digest(parent)
    if scope_id == 'video':
        if children is None:
            raise ValueError('summary_children_required')
        expected = {s['id'] for s in parent['scopes'] if s['id'] != 'video'}
        if len(children) != len(expected) or {c['scope'] for c in children} != expected:
            raise ValueError('summary_child_membership')
        for child in children:
            if any(child[k] != parent[k] for k in IDENTITY):
                raise ValueError('summary_child_owner')
            allowed = ('complete', 'failed', 'withheld', 'pending') if incremental else ('complete', 'failed', 'withheld')
            if child['status'] not in allowed:
                raise ValueError('summary_child_not_terminal')
            if child['status'] == 'complete' and (not child.get('run') or not child.get('result_digest')):
                raise ValueError('summary_child_revision')
        value['chunk_results'] = sorted(copy.deepcopy(children), key=lambda c:c['scope'])
        value['chunk_results_digest'] = digest(value['chunk_results'])
        value['summary_policy'] = ('Chunk results are derived candidates, not independent witnesses. '
            'Report failures and unsampled gaps. Do not average confidence or double-count overlapping frames.')
    elif children is not None:
        raise ValueError('chunk_cannot_select_dependencies')
    return value


def bindable_scope(scope: dict, track_map: dict) -> tuple[dict, dict]:
    """Withhold ambiguous actor entries without losing independent scene claims."""
    counts = Counter(actor['track'] for actor in scope['actors'])
    kept = []
    withheld = Counter()
    for actor in scope['actors']:
        track = actor['track']
        if track not in track_map:
            withheld['unknown_track'] += 1
        elif counts[track] > 1:
            withheld['duplicate_actor'] += 1
        else:
            kept.append(actor)
    return {**scope, 'actors': kept}, dict(withheld)


def prepare_result(operation: str, inp: dict, answer: dict, policy: dict,
                   provider: dict, children: list | None = None) -> dict:
    """Bind fresh generic candidates and additive decisions to existing typed keys.

Uses the same relational normalization as the reviewed saved-result adapter,
but never fabricates an existing parent row for a fresh provider response.
"""
    if len(inp['scopes']) != 1:
        raise ValueError('one_scope_per_task')
    expected = inp['scopes'][0]['id']
    selected = [scope for scope in answer['scopes'] if scope['id'] == expected]
    if len(selected) > 1 and all(scope == selected[0] for scope in selected):
        selected = selected[:1]
    if len(selected) != 1:
        raise ValueError('complete_scope_set')
    # A summary may echo supplied child descriptions. Keep the original answer
    # in its immutable request evidence, but publish only the owned scope.
    scope, actor_withholds = bindable_scope(selected[0], inp['track_map'])
    raw = generic_project({'scopes':[scope]}, inp)
    raw['scope_selection'] = {'requested':expected,
        'ignored_response_scopes':[scope['id'] for scope in answer['scopes'] if scope['id'] != expected],
        'raw_answer_preserved':True}
    if actor_withholds:
        raw['scope_selection']['withheld_actor_entries'] = actor_withholds
    raw.update(scale=True, provider=provider)
    query = {'run':operation, 'source_current':True, 'usable_result':raw,
             'projection_sha256':digest(raw)}
    # Early native packets already have immutable provider replies but omitted
    # this derived count. Read their saved pose rows without rewriting the input.
    stage_input = inp
    if 'supported_pose_observations' not in inp['reuse']:
        supported = sum(
            bool(row.get('xy')) and any(score > 0 for score in (row.get('scores') or []))
            for panel in inp['panels'] for row in panel['observations']
        )
        stage_input = {**inp, 'reuse': {**inp['reuse'], 'supported_pose_observations': supported}}
    stage = stage_project(stage_input, query, policy)
    stage['generic']['state'] = 'produced'
    stage.update(scale=True, new_model_calls=1)
    for item in stage['stages']:
        if item['id'] == 'generic':
            item['state'] = 'completed'
    request = {'operation_id':operation, 'video_id':inp['asset'], 'generic_run':operation}
    generic = {'result':raw, 'receipt_sha256':digest(raw), 'manifest':{}}
    prepared = prepare(request, generic, {'result':stage}, inp)
    prepared['parents'] = []
    prepared.update(scale=True, new_model_calls=1, input_digest=input_digest(inp),
                    scope_id=inp['scopes'][0]['id'])
    prepared['results'][0]['parents'] = []
    # Summary dependencies refer to already committed typed chunk results. The
    # composite owner FK independently rejects any other video's result.
    if inp['scopes'][0]['id'] == 'video':
        if children != inp.get('chunk_results'):
            raise ValueError('summary_dependency_revision')
        prepared['results'][0]['parents'] = [
            {'run':c['run'], 'model':'linked_generic_v1', 'window_id':c['chunk_id']}
            for c in children if c['status'] == 'complete']
        prepared['results'][0]['value']['child_revisions'] = children
    elif children is not None:
        raise ValueError('unexpected_chunk_dependencies')
    return prepared
