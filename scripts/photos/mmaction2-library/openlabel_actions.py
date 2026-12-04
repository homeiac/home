"""Project sampled action candidates with the shared OpenLABEL writer and vocabulary."""
import json
from uuid import NAMESPACE_URL, uuid5


def build_scene(result: dict) -> dict:
    from openlabel_album import stable_id, text_value
    from vocabulary import ROLE_VERSION, ROLES
    text = text_value
    asset = result['asset']
    objects, frames, actions, relations, contexts = {}, {}, {}, {}, {}
    observations = {r['id']: r for r in result['observations']}
    track_ids = {}
    for row in result['observations']:
        uid = stable_id(asset, result['source_sha256'], result['profile'], row['track'])
        track_ids[row['track']] = uid
        objects.setdefault(uid, {'name': row['track'], 'type': 'anonymous_body_track',
            'object_data': {'text': [text('identity_status', 'anonymous_track_candidate')]}})
        x1, y1, x2, y2 = row['box']
        frame = frames.setdefault(str(row['frame_index']), {'objects': {}, 'frame_properties': {
            'source_pts': row['pts'], 'source_time_base': row['time_base'], 'source_origin_pts': row['origin_pts'],
            'source_seconds': row['time'], 'sample_id': row['sample_id'], 'frame_sha256': row['frame_sha256']}})
        frame['objects'][uid] = {'object_data': {'bbox': [{'name': 'body', 'val': [(x1+x2)/2, (y1+y2)/2, x2-x1, y2-y1]}],
            'text': [text('observation_id', row['id']), text('coco17_xy', json.dumps(row['xy'])),
                     text('keypoint_confidence', json.dumps(row['scores'])), text('pose_origin', row['pose_origin'])]}}
    by_sample = {o['sample_id']: o for o in result['observations']}
    for face in result['faces']:
        if face['namespace'] != 'immich':
            raise ValueError('only_canonical_immich_face_ids_may_be_indexed')
        uid = stable_id(asset, face['namespace'], face['face_id'])
        objects[uid] = {'name': face['face_id'], 'type': 'face_detection', 'object_data': {'text': [
            text('face_id', face['face_id']), text('face_namespace', face['namespace']),
            text('identity_status', face['identity_status']), text('body_link_status', face['body_link']['status']),
            text('geometry_status',face.get('geometry_status','in_bounds')),
            text('person_id', face['person_id'] or 'unresolved')]}}
        # Face-only frames also retain coordinates, even without a body match.
        index = next(s['frame_index'] for s in result['frame_inventory'] if s['sample_id'] == face['sample_id'])
        frame = frames.setdefault(str(index), {'objects': {}, 'frame_properties': {
            'source_pts': face['pts'], 'source_time_base': face['time_base'],
            'source_origin_pts': face['origin_pts'], 'source_seconds': face['time'], 'sample_id': face['sample_id']}})
        l, t, r, b = face['box']
        frame['objects'][uid] = {'object_data': {'bbox': [{'name': 'face', 'val': [(l+r)/2, (t+b)/2, r-l, b-t]}],
            'text': [text('confidence_status', face['confidence_status']), text('frame_asset', face['frame_asset'])]}}
        for candidate in face['body_link']['candidate_observations']:
            body = track_ids[observations[candidate]['track']]
            rid = stable_id(uid, candidate, 'spatial_candidate')
            relations[rid] = {'name': 'face_body_spatial_candidate', 'type': 'face_body_spatial_candidate',
                'frame_intervals': [{'frame_start': index, 'frame_end': index}],
                'rdf_subjects': [{'type': 'object', 'uid': uid}], 'rdf_objects': [{'type': 'object', 'uid': body}]}
    for window in result['windows']:
        rows = [observations[o] for o in window['observations']]
        interval = [{'frame_start': rows[0]['frame_index'], 'frame_end': rows[-1]['frame_index']}]
        role_id = stable_id(asset, window['id'], ROLES['unknown'][0])
        contexts[role_id] = {'name': 'Role unresolved', 'type': ROLES['unknown'][0], 'frame_intervals': interval,
            'context_data': {'text': [text('vocabulary_release', ROLE_VERSION), text('track', window['track']),
                                      text('status', 'not_inferred_from_action_class')]}}
        for head, output in window.get('models', {}).items():
            inventory = result['class_inventories'][head]
            best = max(range(len(output['scores'])), key=output['scores'].__getitem__)
            uid = stable_id(asset, result['profile'], window['id'], head)
            actions[uid] = {'name': inventory['labels'][best], 'type': 'model_candidate/'+head+'/'+str(best),
                'frame_intervals': interval, 'action_data': {'text': [text('review_status', 'unreviewed'),
                    text('score_semantics', inventory['score_semantics']), text('window_id', window['id']),
                    text('class_inventory_sha256', inventory['labels_sha256']),
                    text('all_class_scores', json.dumps(output['scores']))],
                    'num': [{'name': 'source_start_seconds', 'val': window['start']},
                            {'name': 'source_end_seconds', 'val': window['end']}]}}
            relations[stable_id(uid, 'actor')] = {'name': 'candidate_actor', 'type': 'candidate_actor',
                'rdf_subjects': [{'type': 'action', 'uid': uid}],
                'rdf_objects': [{'type': 'object', 'uid': track_ids[window['track']]}]}
    return {'openlabel': {'metadata': {'schema_version': '1.0.0', 'vocabulary_release': 'album-3',
        'cricket_vocabulary_release': ROLE_VERSION, 'source_sha256': result['source_sha256'],
        'source_version': result['source_version'], 'pipeline_profile': result['profile'],
        'source_binding_digest': result['source_binding_digest'], 'semantic_acceptance': 'unreviewed'},
        'objects': objects, 'frames': frames, 'actions': actions, 'relations': relations, 'contexts': contexts}}


ALBUM = str(uuid5(NAMESPACE_URL, 'homeiac/household-video/mmaction2-candidates-v1'))
