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
        for check, source, target in (('poses', 'frames', 'native_frames'),
                                      ('poses', 'observations', 'native_observations'),
                                      ('actions', 'actions', 'native_action_results')):
            compare(check, target + '_read', rows(native[source]), rows(item.get(target, [])),
                    'service_read', 'postgres.' + source, 'api.' + target)
        add('actions', 'native_action_availability', 'action_annotation',
            'available' if native['actions'] else 'absent',
            {'source_current_results':len(native['actions'])},
            'Read equality is not action completion. Native model candidates and free-text activities do not prove OpenLABEL vocabulary mapping or actor relations.')
        mapping = native.get('openlabel', {})
        if mapping.get('status') == 'access_denied':
            add('actions', 'openlabel_read_access', 'service_read', 'gap',
                {'table':'public.openlabel_album_scene','reader_can_select':False},
                'The service cannot read the canonical OpenLABEL scene table. Mapping availability remains unknown until that authority is readable.')
        elif mapping.get('status') == 'available':
            scenes = mapping['scenes']
            current_scenes = [s for s in scenes if all(
                s.get('scene',{}).get('openlabel',{}).get('metadata',{}).get(key) == item[field]
                for key,field in (('source_sha256','source_sha256'),('source_binding_digest','binding_digest')))]
            mapped = [a for s in current_scenes for a in s['scene']['openlabel'].get('actions',{}).values()
                      if re.fullmatch(r'ACT\.[0-9]+',a.get('type',''))]
            add('actions', 'openlabel_action_mapping', 'action_annotation',
                'available' if mapped else 'absent',
                {'latest_scenes':len(scenes),'source_current_scenes':len(current_scenes),
                 'mapped_actions':len(mapped)},
                'Counts source-bound local ACT vocabulary mappings separately from free text and model_candidate classes. Availability alone does not validate every actor relation or prove producer completion.')
        else:
            add('actions','openlabel_action_mapping','undetermined','unknown',
                {'authority_status':mapping.get('status','not_checked')},
                'Canonical OpenLABEL mappings have not been verified; free-text activities do not satisfy this check.')
        members = {frame['sample'] for frame in native['frames']}
        receipts = {}
        for frame in native['face_frames']:
            sample = frame['sample_id']
            if sample not in members or sample in receipts:
                continue
            evidence = frame['evidence']
            detected = evidence.get('native', {}).get('state') == 'detected'
            faces = evidence.get('native', {}).get('faces')
            recognized = evidence.get('recognition', {}).get('complete') is True
            assigned = isinstance(faces, list) and all(face.get('person_id') for face in faces)
            receipts[sample] = detected and (recognized or assigned)
        complete = sum(receipts.values())
        add('faces', 'native_face_backlog', 'face_processing',
            'pass' if members and complete == len(members) else 'pending' if members else 'unknown',
            {'retained_frames': len(members), 'verified_frames': complete,
             'remaining_frames': len(members) - complete},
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
    can_read = db.execute("SELECT has_table_privilege(current_user,'public.openlabel_album_scene','SELECT')").fetchone()[0]
    output['openlabel'] = {'status':'access_denied'}
    if can_read:
        scenes = db.execute('''SELECT to_jsonb(s) FROM (
            SELECT DISTINCT ON(album) album,revision,digest,scene
            FROM public.openlabel_album_scene WHERE asset=%s::uuid
            ORDER BY album,revision DESC) s LIMIT 5001''',(asset,)).fetchall()
        if len(scenes)>5000:raise ValueError('diagnosis_openlabel_limit')
        output['openlabel']={'status':'available','scenes':[r[0] for r in scenes]}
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
