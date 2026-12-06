"""Preserve saved narrative evidence while attaching source-scoped identities."""
from copy import deepcopy

from identity_backfill import result_value


def test_identity_backfill_scopes_links_and_preserves_saved_body_evidence():
    original = {'face_id':'original','person_id':'one','evidence_scope':'original_video'}
    inside = {'face_id':'inside','person_id':'two','evidence_scope':'retained_frame',
              'time':1,'frame_asset':'frame','sample_id':'sample','track':None}
    outside = {'face_id':'outside','person_id':'three','evidence_scope':'retained_frame','time':3}
    prior = {**inside,'person_id':None,'track':'T1','observation_id':'witness',
             'association':'candidate_unique_same_frame_containment'}
    saved = {'scope':{'id':'clip','start':0,'end':2,'description':{'value':'original description'},
                      'actors':[{'roles':[{'face_links':[prior]}]}]},
             'shared':{'context':{'saved_locations':[{'place':'recorded'}]},'native_face_links':[prior]}}
    before = deepcopy(saved)
    projected = result_value(saved,[original,inside,outside])
    assert saved == before
    assert projected['scope']['description'] == before['scope']['description']
    assert projected['shared']['context'] == before['shared']['context']
    [link] = projected['shared']['native_face_links']
    assert (link['face_id'],link['person_id'],link['track']) == ('inside','two','T1')
    assert projected['scope']['actors'][0]['roles'][0]['face_links'] == [link]
    saved['scope'].update(id='video',end=3)
    assert {f['face_id'] for f in result_value(saved,[original,inside,outside])
            ['shared']['native_face_links']} == {'original','inside','outside'}
