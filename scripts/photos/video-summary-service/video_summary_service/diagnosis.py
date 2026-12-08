"""Deterministic boundary checks. Missing output alone never proves failed ingest."""
import hashlib
import json
import re

PROFILE = 'video-evidence-diagnosis-v1'
CHECKS = ('faces', 'people', 'location', 'actions', 'poses', 'audio', 'publication', 'artifact')


def digest(value: object) -> str:
    """Fingerprint metadata, not media bytes or credentials."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    default=str, allow_nan=False).encode()).hexdigest()


def rows(value: list) -> list[str]:
    """Compare unordered records without losing coordinates within each record."""
    return sorted(json.dumps(row, sort_keys=True, default=str) for row in value)


def artifact_manifest(clip: dict) -> dict:
    """Summarize existing HTML metadata without sending video, names or coordinates."""
    features = {
        'faces': [[f['sample'], face] for f in clip.get('frames', []) for face in f.get('faces', [])],
        'poses': [[f['sample'], o] for f in clip.get('frames', [])
                  for o in f.get('observations', []) if o.get('xy')],
        'location': clip.get('location'), 'audio': clip.get('audio'),
        'actions': [clip.get('activity'), clip.get('hand_interactions'), clip.get('chunks')],
        'narrative': clip.get('narrative'),
    }
    return {**{key: clip.get(key) for key in
        ('asset', 'source_sha256', 'binding_digest', 'run', 'summary_receipt_sha256')},
        'features': {key: {'sha256': digest(rows(value) if key in ('faces', 'poses') else value),
                            'count': len(value) if key in ('faces', 'poses') else int(bool(value))}
                     for key, value in features.items()}}


def validate_artifact(value: dict | None) -> None:
    """Accept only a bounded metadata manifest; never accept a server file path/URL."""
    if value is None:
        return
    keys = {'asset', 'source_sha256', 'binding_digest', 'run', 'summary_receipt_sha256', 'features'}
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError('invalid_artifact_manifest')
    if any(not isinstance(value[k], str) or not 1 <= len(value[k]) <= 200 for k in keys - {'features'}):
        raise ValueError('invalid_artifact_binding')
    if not isinstance(value['features'], dict) or set(value['features']) != {
            'faces', 'poses', 'location', 'audio', 'actions', 'narrative'}:
        raise ValueError('invalid_artifact_features')
    for feature in value['features'].values():
        if (not isinstance(feature, dict) or set(feature) != {'sha256', 'count'}
                or not isinstance(feature['sha256'], str) or len(feature['sha256']) != 64
                or any(c not in '0123456789abcdef' for c in feature['sha256'])
                or type(feature['count']) is not int or not 0 <= feature['count'] <= 100000):
            raise ValueError('invalid_artifact_feature')


def classify(item: dict, authority: dict, checks: list[str], artifact: dict | None = None) -> dict:
    """Identify observed gaps and distinguish their location from their unknown cause."""
    validate_artifact(artifact)
    findings = []

    def add(check: str, code: str, layer: str, verdict: str, evidence: dict, explanation: str) -> None:
        if check in checks:
            findings.append(dict(check=check, code=code, layer=layer, verdict=verdict,
                                 evidence=evidence, explanation=explanation))

    def compare(check: str, code: str, expected: object, actual: object, layer: str,
                source_path: str, target_path: str) -> None:
        add(check, code, layer, 'pass' if expected == actual else 'gap',
            {'source': source_path, 'target': target_path,
             'expected_sha256': digest(expected), 'actual_sha256': digest(actual)},
            'Evidence is preserved.' if expected == actual else
            'Evidence differs at this boundary. This does not establish an upstream ingest failure.')

    native = authority.get('native')
    same_source = native is not None and all(native.get(k) == item.get(k)
                                             for k in ('source_sha256','binding_digest'))
    if not same_source:
        for check in ('faces', 'poses', 'actions'):
            add(check, 'native_authority_unverified', 'undetermined', 'unknown',
                {'authority_status': authority.get('native_status', 'not_checked')},
                'Native authority is unavailable or its source differs; do not blame ingest or the reader.')
    else:
        from .frame_metadata import recover
        native={**native,'frames':recover(item,native['frames'],native['face_frames'])}
        for check, source, target in (('poses', 'frames', 'native_frames'),
                                      ('poses', 'observations', 'native_observations'),
                                      ('actions', 'actions', 'native_action_results')):
            compare(check, target + '_read', rows(native[source]), rows(item.get(target, [])),
                    'service_read', 'postgres.' + source, 'api.' + target)
        from .face_status import processing_status
        status=processing_status(native['frames'],native['face_frames'])
        add('faces', 'native_face_backlog', 'face_processing',
            {'complete':'pass','incomplete':'pending','unknown':'unknown'}[status['status']],
            {'retained_frames':status['retained_frames'],'verified_frames':status['completed_frames'],
             'remaining_frames':status['remaining_frames']},
            'Uses the dashboard detection/recognition completion rule. Completion does not prove a person match, life stage or action.')

    immich = authority.get('immich') if same_source else None
    if immich is None:
        for check in ('faces', 'people', 'location'):
            add(check, 'immich_authority_unavailable', 'undetermined', 'unknown',
                {'status': authority.get('immich_status', 'not_checked')},
                'The authoritative Immich read did not succeed; missing API fields are not evidence of absent source data.')
    else:
        source_faces = [[r['asset'], f] for r in immich for f in r.get('faces', [])]
        api_faces = [[r['asset'], f] for r in item.get('immich_saved_context', {}).get('records', [])
                     for f in r.get('faces', [])]
        compare('faces', 'face_coordinates_read', rows(source_faces), rows(api_faces),
                'service_read', 'immich.faces', 'api.immich_saved_context.records.faces')
        assigned = sum(bool(f.get('person_id')) for _, f in source_faces)
        add('people', 'native_person_assignment', 'identity_assignment',
            'pass' if source_faces and assigned == len(source_faces) else 'absent' if not source_faces else 'unknown',
            {'faces': len(source_faces), 'assigned': assigned,
             'original_asset_faces': sum(asset == item['asset'] for asset, _ in source_faces),
             'retained_frame_faces': sum(asset != item['asset'] for asset, _ in source_faces)},
            'Native person assignments are distinct from face detection and body/action association. An unmatched face alone is not a processing failure.')
        expected_names = sorted({(f['person_id'], f['name']) for _, f in source_faces if f.get('name')})
        actual_names = sorted({(p['person_id'], p['name']) for p in item.get('people', {}).get('named_people', [])})
        compare('people', 'named_people_read', expected_names, actual_names, 'service_read',
                'immich.face_person_assignments', 'api.people.named_people')
        original = next((r for r in immich if r['asset'] == item['asset']), None)
        if original:
            loc = original.get('location') or {}
            present = any((loc.get('place') or {}).values()) or all(loc.get(k) is not None for k in ('latitude', 'longitude'))
            expected = {k: loc.get(k) for k in ('latitude', 'longitude', 'place')} if present else None
            got = item.get('recorded_location')
            actual = {k: got.get(k) for k in ('latitude', 'longitude', 'place')} if got else None
            compare('location', 'recorded_location_read', expected, actual, 'service_read',
                    'immich.original.location', 'api.recorded_location')

    prep = item.get('saved_preparation', {})
    scope = item.get('saved_result', {}).get('scope', {})
    observations = [r for panel in prep.get('panels', []) for r in panel.get('observations', [])]
    stage_known = sum(r.get('life_stage') not in (None, '', 'unknown', 'unassessed') for r in observations)
    add('people', 'life_stage_producer_unverified', 'undetermined', 'unknown',
        {'prepared_observations': len(observations), 'known_saved_stages': stage_known},
        'Prepared stage availability alone does not prove whether the life-stage producer ran, abstained, is queued, or its output was dropped. Inspect that producer receipt before attributing a cause.')
    if prep.get('status') == 'verified':
        links = prep.get('face_links', [])
        named = sum(bool(f.get('person_id')) for f in links)
        add('people', 'prepared_person_links', 'preparation_snapshot', 'pass' if named else 'unknown',
            {'saved_links': len(links), 'named_links': named, 'packet_sha256': prep.get('sha256')},
            'This describes the frozen packet, not current Immich recognition. Empty links do not prove failed face ingest; dependency timing and refresh must be checked.')

    publication = item.get('summary_publication', {})
    current = publication.get('status') == 'current'
    add('publication', 'saved_summary_revision', 'summary_publication',
        'pass' if current else 'pending' if publication.get('status') == 'pending' else 'unknown',
        {k: publication.get(k) for k in ('status', 'composer_version', 'input_sha256', 'payload_sha256')},
        'Checks whether the saved summary matches the captured evidence. Pending publication is not missing ingest.')
    if current:
        merged = item.get('consolidated_summary', {})
        compare('location', 'summary_location', item.get('recorded_location'),
                merged.get('location', {}).get('record'), 'summary_composition',
                'api.recorded_location', 'saved_summary.location.record')
        compare('audio', 'summary_transcript', rows(item.get('transcript_segments', [])),
                rows(merged.get('audio', {}).get('segments', [])), 'summary_composition',
                'api.transcript_segments', 'saved_summary.audio.segments')
        names = sorted((p['person_id'], p['name']) for p in item.get('people', {}).get('named_people', []))
        shown = sorted((p['person_id'], p['name']) for p in merged.get('faces', {}).get('named_people', []))
        compare('people', 'summary_people', names, shown, 'summary_composition',
                'api.people.named_people', 'saved_summary.faces.named_people')
        from .identity_narrative import resolve_scope
        resolved = resolve_scope(item, scope)
        expected = resolved.get('actor_identities', {})
        actual = item.get('identity_resolved', {}).get('actor_identities', {})
        identities = lambda value: sorted((track, person['person_id'], person['name'])
                                           for track, person in value.items())
        compare('people', 'summary_actor_identity', identities(expected), identities(actual),
                'summary_composition', 'current_same_frame_face_body_links', 'saved_summary.actor_identities')
        description = item.get('identity_resolved', {}).get('description', {}).get('value', '')
        group = resolved.get('description', {}).get('identity_group')
        if group:
            wanted = resolved['description']['value']
            preserved = description == wanted and wanted in (merged.get('narrative') or '')
            add('people', 'summary_named_group', 'summary_composition', 'pass' if preserved else 'gap',
                {'people':group['people'],'evidence_frames':group['evidence_frames'],
                 'expected_description_sha256':digest(wanted),'saved_description_sha256':digest(description)},
                'Every cited body has an unambiguous same-frame face identity and the named group is unchanged across the cited frames. '
                + ('The saved narrative preserves those names.' if preserved else 'The saved narrative omits the verified group names.'))
        elif expected and isinstance(description,str) and re.match(r'(?i)^(?:a |the |two |three |\d+ )?(?:person|people|man|woman)\b', description):
            add('people', 'generic_narrative_with_named_actors', 'summary_composition', 'unknown',
                {'named_actor_tracks': len(expected)},
                'Named actor evidence exists but the description still starts generically. Verify the described subject/group in every cited frame before declaring a naming omission or rewriting it.')
        action = resolved.get('activity', {})
        if action.get('identity_group'):
            compare('actions', 'summary_named_group_action', action.get('value'),
                    merged.get('actions', {}).get('scene', {}).get('value'), 'summary_composition',
                    'verified_group_action', 'saved_summary.actions.scene')
        actor_actions = [(a['track'],a['name'],a['activity'].get('value')) for a in resolved.get('actors', [])
                         if a.get('name') and a.get('activity', {}).get('identity_evidence')]
        if actor_actions:
            shown_actions = [(a['track'],a.get('name'),a.get('activity',{}).get('value'))
                             for a in merged.get('actions', {}).get('actors', [])
                             if a.get('name') and a.get('activity', {}).get('identity_evidence')]
            compare('actions', 'summary_named_actor_actions', sorted(actor_actions), sorted(shown_actions),
                    'summary_composition', 'verified_actor_actions', 'saved_summary.actions.actors')
        from .identity_narrative import video_narrative
        checked_clips=[{**clip,'identity_resolved':resolve_scope(item,clip['scope'])} for clip in item.get('clips',[])]
        named_narrative=video_narrative(resolved,checked_clips,item.get('people',{}).get('named_people',[]))
        companion_actions=[a for a in named_narrative.get('actor_actions',[]) if a.get('companion_identity')]
        if companion_actions:
            text=merged.get('narrative') or ''
            preserved=all(a['value'] in text and a['original_value'] not in text for a in companion_actions)
            add('actions','summary_companion_identity','summary_composition','pass' if preserved else 'gap',
                {'resolvable_references':len(companion_actions),
                 'expected_actions_sha256':digest([a['value'] for a in companion_actions])},
                'An action still refers to the other person even though the same two uniquely named bodies '
                'are verified in every cited action frame.' if not preserved else
                'Spatial companion references use the uniquely supported name and retain the original claim as evidence.')
        from .identity_narrative import COMPANION
        unresolved=[a for a in named_narrative.get('actor_actions',[]) if COMPANION.search(a['value'])]
        if unresolved:
            add('actions','companion_identity_unverified','undetermined','unknown',
                {'unresolved_references':len(unresolved)},
                'The saved action mentions another person but its participant cannot be uniquely bound in every cited frame. '
                'Inspect participant-role evidence; video-level names alone cannot resolve this reference.')
        if named_narrative.get('identified_people') or named_narrative.get('actor_actions'):
            preserved=named_narrative['value'] in (merged.get('narrative') or '')
            add('people','summary_named_action_narrative','summary_composition','pass' if preserved else 'gap',
                {'expected_sha256':digest(named_narrative['value']),
                 'named_actions':len(named_narrative['actor_actions'])},
                'The displayed narrative must name known people and contain verified whole-video and chunk actor/action sentences. Presence alone never assigns an action. Separate names and action fields do not satisfy this check.')
        missing_actions=named_narrative.get('people_without_individually_bound_actions',[])
        if missing_actions:
            add('actions','individual_action_attribution_unverified','undetermined','unknown',
                {'known_people_without_bound_actions':missing_actions},
                'These identities are available, but no individually bound action was saved. Inspect actor/action producer receipts before distinguishing missing work from withholding; retain known names in the summary.')
        generic = len(item.get('activity_candidates', []))
        compare('actions', 'summary_action_coverage', generic,
                merged.get('actions', {}).get('activity_candidates'), 'summary_composition',
                'api.activity_candidates.count', 'saved_summary.actions.activity_candidates')
        if 'hand_interactions' in scope:
            event_keys = lambda events: rows([{k:e.get(k) for k in
                ('track','object_track','rubbing_label','statue_rubbing_candidate')} for e in events])
            compare('actions', 'saved_interaction_coverage', event_keys(scope['hand_interactions']),
                    event_keys(merged.get('statue_interactions', {}).get('events', [])),
                    'summary_composition', 'saved_result.scope.hand_interactions',
                    'saved_summary.statue_interactions.events')
        for field in ('native_frames','native_observations'):
            compare('poses', 'summary_' + field, len(item.get(field, [])),
                    merged.get('pose_tracking', {}).get(field), 'summary_composition',
                    'api.' + field + '.count', 'saved_summary.pose_tracking.' + field)
    add('audio', 'asr_producer_status', 'undetermined', 'unknown',
        {'saved_segments': len(item.get('transcript_segments', [])),
         'reported_status': item.get('consolidated_summary', {}).get('audio', {}).get('status')},
        'No transcript does not prove failed transcription or silence. Source ASR task/receipt is required to distinguish pending, no speech and missing output.')

    if 'artifact' in checks:
        if artifact is None:
            add('artifact', 'artifact_not_supplied', 'undetermined', 'unknown', {},
                'Supply the delivered HTML metadata manifest to check its contents. API availability cannot prove boxes were drawn.')
        elif any(artifact[k] != item.get(k) for k in ('asset', 'source_sha256', 'binding_digest')):
            add('artifact', 'artifact_source_mismatch', 'artifact_selection', 'gap', {},
                'The supplied artifact describes another asset or source revision; do not compare its overlays.')
        elif not current:
            add('artifact', 'current_render_input_unavailable', 'undetermined', 'unknown', {},
                'A current saved summary is required before comparing render inputs.')
        else:
            from .highlights import normalize, HighlightError
            try:
                expected = artifact_manifest(normalize(item, 'diagnosis', {}, {}))
            except (HighlightError, KeyError, TypeError, ValueError) as error:
                add('artifact', 'renderer_rejected_evidence', 'render_preparation', 'unknown',
                    {'error_type': type(error).__name__}, 'Current renderer cannot prepare this evidence; inspect its binding/coverage requirements.')
            else:
                if any(artifact[k] != expected[k] for k in ('run', 'summary_receipt_sha256')):
                    add('artifact', 'older_or_different_summary_revision', 'artifact_snapshot', 'gap', {},
                        'Artifact and current reader use different summary revisions.')
                for feature, actual in artifact['features'].items():
                    desired = expected['features'][feature]
                    add('artifact', 'artifact_' + feature, 'artifact_snapshot',
                        'pass' if actual == desired else 'gap', {'delivered': actual, 'current_render': desired},
                        'Delivered metadata matches current render inputs.' if actual == desired else
                        'Delivered metadata differs from what the current renderer produces. Without historical input/renderer provenance, stale input and an old renderer defect cannot be distinguished. Custom titles, display names or excerpt selections may also explain differences.')
        add('artifact', 'browser_render_not_observed', 'browser_render', 'unknown', {},
            'Metadata checks do not prove canvas visibility, seeking, layout or video decoding. A browser check is still required.')
    return {'profile': PROFILE, 'asset': item.get('asset'), 'source_sha256': item.get('source_sha256'),
            'findings': findings, 'confirmed_gap_layers': sorted({f['layer'] for f in findings if f['verdict'] == 'gap'}),
            'unknown_checks': [f['code'] for f in findings if f['verdict'] == 'unknown'],
            'root_cause_policy': 'Report proven boundaries separately from causal hypotheses; no inference or repair is performed.',
            'capture_consistency': 'Bounded source-matched reads; PostgreSQL and Immich are not one atomic snapshot.',
            'model_calls': 0, 'writes': 0}


def read_native(db, asset: str) -> dict | None:
    """Read native authorities independently of the summary projection."""
    source = db.execute('''SELECT n.source_version,b.binding_digest
        FROM household_video_index.partition_data n JOIN household_video_index.provenance_data b USING(asset)
        WHERE n.asset=%s''', (asset,)).fetchone()
    if not source:
        return None
    output = {'source_sha256': source[0], 'binding_digest': source[1]}
    for key, query in {
        'frames': 'SELECT to_jsonb(f) FROM household_video_index.frames f WHERE asset=%s',
        'observations': 'SELECT to_jsonb(f) FROM household_video_index.observations f WHERE asset=%s',
        'actions': 'SELECT to_jsonb(f) FROM household_video_current_actions f WHERE asset=%s',
        'face_frames': "SELECT to_jsonb(f) FROM household_video_native_face_frames f WHERE asset=%s AND evidence->>'source_sha256'=%s ORDER BY observed DESC,source_version DESC",
    }.items():
        args = (asset, source[0]) if key == 'face_frames' else (asset,)
        values = db.execute(query + ' LIMIT 5001', args).fetchall()
        if len(values) > 5000:
            raise ValueError('diagnosis_evidence_limit')
        output[key] = [r[0] for r in values]
    output['actions'] = [r for r in output['actions'] if
                         r.get('source_sha256') == source[0] and r.get('binding_digest') == source[1]]
    return output


def run(video: str, checks: list[str], artifact: dict | None = None) -> dict:
    """Execute one deterministic diagnostic using existing read-only service routes."""
    from . import api, immich
    validate_artifact(artifact)
    if not checks or len(checks) != len(set(checks)) or set(checks) - set(CHECKS):
        raise ValueError('invalid_diagnosis_checks')
    video = api.video_identifier(video)
    try:
        items = api.query_video(video)
    except Exception as error:
        return {'profile': PROFILE, 'status': 'evidence_read_unavailable', 'findings': [
            {'check':'publication','code':'service_evidence_read_failed','layer':'service_read',
             'verdict':'unknown','evidence':{'error_type':type(error).__name__},
             'explanation':'The read failed. This does not establish whether source data is missing.'}],
             'model_calls':0,'writes':0}
    if len(items) != 1:
        return {'profile': PROFILE, 'status': 'ambiguous_video' if items else 'video_not_found',
                'findings': [], 'model_calls': 0, 'writes': 0}
    item = items[0]
    authority = {}
    try:
        with api.read_database('15s') as db:
            authority['native'] = read_native(db, item['asset'])
        authority['native_status'] = 'available'
    except Exception as error:
        authority['native_status'] = type(error).__name__
    try:
        native = authority.get('native')
        if native is None or any(native[k] != item[k] for k in ('source_sha256','binding_digest')):
            raise ValueError('native_frame_membership_unavailable')
        ids = list(dict.fromkeys([item['asset'], *(r['frame_asset'] for r in native['face_frames']
            if r['evidence'].get('binding_digest') == item['binding_digest'])]))
        if len(ids) > 300:
            raise ValueError('diagnosis_immich_limit')
        found = immich.records({item['asset']: ids})
        if (item['asset'], item['asset']) not in found or len(found) != len(ids):
            raise ValueError('incomplete_immich_authority')
        authority['immich'] = list(found.values())
        authority['immich_status'] = 'available'
    except Exception as error:
        authority['immich_status'] = type(error).__name__
    return classify(item, authority, checks, artifact)
