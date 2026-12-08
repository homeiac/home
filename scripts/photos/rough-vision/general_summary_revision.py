"""Plan whole-video summary revisions from source-bound chunk receipts."""
import re

from enrichment_repository import digest

DRAFT_MODELS = {
    'linked_generic_v1': 'linked_generic_video_draft_v1',
    'linked_specific_decision_v1': 'linked_specific_video_draft_v1',
}
TERMINAL = ('complete', 'failed', 'withheld')
INITIAL_DRAFT_FRAMES = 4
REVIEW_CONTRACT_VERSION = 2


def comparison_values(scope: dict) -> set[str]:
    """Use exact normalized claims for the zero-inference duplicate fast path."""
    keys = ('description', 'activity', 'objects_setting', 'audio_summary')
    claims = [(key, scope.get(key, {})) for key in keys]
    for actor in scope.get('actors', []):
        track = actor.get('source_track') or actor['track']
        claims.append((f'actor:{track}:activity', actor.get('activity', {})))
        claims.extend((f'actor:{track}:role', role) for role in actor.get('roles', []))
    values = {
        key + ':' + re.sub(r'\s+', ' ', claim['value']).strip().casefold()
        for key, claim in claims
        if isinstance(claim.get('value'), str) and claim['value'] != 'unknown'
        and not claim.get('binding_errors') and claim.get('usable_confidence') is not None
    }
    reconciliation = scope.get('reconciliation', {})
    if reconciliation.get('usable_status') == 'contradicted':
        values.add('contradiction:' + reconciliation.get('reason', '').strip().casefold())
    return values


def plan_revision(children: list[dict], previous: dict | None, *,
                  minimum_frames: int = INITIAL_DRAFT_FRAMES) -> dict | None:
    """Separate coverage changes from new claims requiring semantic review."""
    final = all(child['status'] in TERMINAL for child in children)
    coverage = [{key: child[key] for key in ('task', 'scope', 'status', 'result_digest', 'reason')}
                for child in children]
    coverage_digest = digest(coverage)
    if previous and previous['revision']['coverage_digest'] == coverage_digest:
        return None
    completed = [child for child in children if child['status'] == 'complete']
    witness_frames = {index for child in completed for index in child['result'].get('frame_indices', [])}
    if not previous and not final and (not completed or len(witness_frames) < max(1, minimum_frames)):
        return None
    considered = set(previous['revision']['considered_runs']) if previous else set()
    known = comparison_values(previous['scope']) if previous else set()
    for child in completed:
        if child['run'] in considered:
            known.update(comparison_values(child['result']))
    candidates = [child['scope'] for child in completed if child['run'] not in considered
                  and comparison_values(child['result']) - known]
    return {
        'final': final,
        'completed_witness_frames': len(witness_frames),
        'initial_minimum_frames': minimum_frames,
        'mode': 'review' if previous and candidates else 'carry' if previous else 'initial',
        'previous_run': previous['run'] if previous else None,
        'coverage_digest': coverage_digest,
        'considered_runs': [child['run'] for child in completed],
        'candidate_scopes': candidates,
    }


def revision_schema(schema: dict) -> dict:
    """Require an explicit materiality decision when a prior summary exists."""
    schema['properties']['summary_impact'] = {
        'type': 'object', 'additionalProperties': False,
        'properties': {
            'decision': {'type': 'string', 'enum': ['material', 'already_covered']},
            'chunk_scopes': {'type': 'array', 'items': {'type': 'string'}},
            'reason': {'type': 'string'},
        },
        'required': ['decision', 'chunk_scopes', 'reason'],
    }
    schema['required'].append('summary_impact')
    return schema


def impact_decision(answer: dict, revision: dict) -> dict:
    """Check semantic decisions against the exact new scope IDs offered to the reviewer."""
    if revision['mode'] == 'initial':
        return {'decision': 'initial'}
    if revision['mode'] == 'carry':
        return {'decision': 'already_covered', 'reason': 'no new bound claims'}
    impact = answer['summary_impact']
    cited = set(impact['chunk_scopes'])
    if (len(cited) != len(impact['chunk_scopes']) or not cited <= set(revision['candidate_scopes'])
            or (impact['decision'] == 'material' and not cited)):
        raise ValueError('summary_impact_scope')
    if not impact['reason'].strip():
        raise ValueError('summary_impact_reason')
    if impact['decision'] == 'already_covered' and answer['scopes']:
        raise ValueError('coverage_review_must_not_rewrite_prose')
    return impact


def attach_revision(prepared: dict, children: list[dict], revision: dict, decision: dict) -> dict:
    """Keep drafts out of final-only readers and attach exact current dependencies."""
    whole, specific = prepared['results']
    whole['value']['child_revisions'] = children
    whole['value']['summary_revision'] = {**revision, 'impact': decision}
    whole['parents'] = [
        {'run': c['run'], 'model': 'linked_generic_v1', 'window_id': c['chunk_id']}
        for c in children if c['status'] == 'complete'
    ]
    if revision['previous_run']:
        whole['parents'].append({'run': revision['previous_run'],
                                 'model': DRAFT_MODELS['linked_generic_v1'], 'window_id': 'video'})
    if not revision['final']:
        for result in prepared['results']:
            result['model'] = DRAFT_MODELS[result['model']]
    specific['parents'] = [{'run': prepared['run'], 'model': whole['model'], 'window_id': 'video'}]
    return prepared
