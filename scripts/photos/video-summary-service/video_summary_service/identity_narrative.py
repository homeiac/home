"""Bind anonymous visual wording to current named faces after visual inference."""
import re

SUBJECT = re.compile(r'\b(?:[Aa]|[Tt]he) (?:person|man|woman)\b(?!-)|^(?:Person|Man|Woman)\b(?!-)')
SCENE_SUBJECT = re.compile(r'(^|[.!?]\s+)((?:[Aa]|[Tt]he) (?:person|man|woman)\b(?!-)|(?:Person|Man|Woman)\b(?!-))')


def resolve_scope(item: dict, scope: dict) -> dict:
    """Resolve singular subjects only with source-current, same-frame body links.

    Original-asset face membership alone never identifies a depicted actor.
    Multiple visible people or conflicting face identities withhold rewriting.
    Raw model claims remain available under original_value and saved_result.
    """
    frames={f['sample']:f for f in item.get('native_frames',[])}
    panels={p['frame_index']:p for p in item.get('saved_preparation',{}).get('panels',[]) if 'frame_index' in p}
    objects={e.get('object_track') for e in scope.get('hand_interactions',[]) if e.get('object_track')}
    allowed=set(scope.get('frame_indices',panels))
    links=[];counts={}
    for index,panel in panels.items():
        if index not in allowed:continue
        sample=panel['sample'];frame=frames.get(sample['id'])
        if not frame:continue
        meta=frame['metadata']
        if (meta.get('source_sha256')!=item.get('source_sha256')
            or frame['frame_digest']!=sample.get('sha256')
            or meta.get('sha256')!=sample.get('sha256')
            or meta.get('geometry')!=sample.get('geometry')):continue
        observations=[o for o in panel['observations'] if o['track'] not in objects]
        counts[index]=len(observations)
        for person in item.get('people',{}).get('named_people',[]):
            for face in person.get('evidence',[]):
                if (face.get('binding')!='source_current_immich_keyframe'
                    or face.get('sample_id')!=sample['id']
                    or face.get('image_size')!=meta['geometry']['output']):continue
                box=face.get('box',[])
                if len(box)!=4:continue
                hits=[]
                for row in observations:
                    body=row.get('box') or []
                    if (len(body)==4 and body[0]<=box[0]<box[2]<=body[2]
                        and body[1]<=box[1]<box[3]<=body[3]):hits.append(row)
                if len(hits)==1:
                    links.append({'track':hits[0]['track'],'person_id':person['person_id'],
                                  'name':person['name'],'frame_index':index,'sample_id':sample['id'],
                                  'frame_sha256':sample['sha256'],'face_id':face['face_id'],
                                  'method':'source_current_keyframe_unique_body_containment'})
    def identity(selected: list[dict]) -> dict | None:
        return selected[0] if selected and len({p['person_id'] for p in selected})==1 else None

    def claim(value: dict, track: str | None = None) -> dict:
        result=dict(value)
        evidence=value.get('evidence_frames',[])
        selected=[p for p in links if p['frame_index'] in evidence and (track is None or p['track']==track)]
        person=identity(selected)
        if len({p['person_id'] for p in links if track is None or p['track']==track})!=1:
            person=None
        # A generic scene subject must be singular in every cited view. A
        # track-scoped claim instead uses that exact actor's bound face links.
        if track is None and (not evidence or any(
            counts.get(f)!=1 or not any(p['frame_index']==f for p in selected)
            for f in evidence
        )):
            person=None
        if person and isinstance(value.get('value'),str):
            # A track-scoped action can mention another person as its object.
            # Only its leading subject is attributable to this actor.
            if track is not None:
                match=SUBJECT.match(value['value'])
                result['value']=(person['name']+value['value'][match.end():]) if match else value['value']
            else:
                result['value']=SCENE_SUBJECT.sub(lambda match:match[1]+person['name'],value['value'])
            result['original_value']=value['value']
            result['identity_evidence']=selected
        return result

    resolved={key:claim(scope.get(key,{})) for key in ('description','activity','objects_setting')}
    resolved['actor_identities']={}
    resolved['actors']=[]
    for actor in scope.get('actors',[]):
        selected=[p for p in links if p['track']==actor['track']]
        person=identity(selected)
        if person:resolved['actor_identities'][actor['track']]={
            'name':person['name'],'person_id':person['person_id'],'evidence':selected}
        resolved['actors'].append({**actor,
            **{key:claim(actor.get(key,{}),actor['track']) for key in ('appearance','activity','face_visibility')},
            'roles':[claim(role,actor['track']) for role in actor.get('roles',[])],
            'name':person['name'] if person else None})
    resolved['hand_interactions']=[]
    for event in scope.get('hand_interactions',[]):
        person=identity([p for p in links if p['track']==event['track']])
        value=dict(event)
        if person:
            value['actor_name']=person['name'];value['person_id']=person['person_id']
            if value.get('summary'):
                value['original_summary']=value['summary']
                value['summary']=person['name']+' is '+value['summary'][0].lower()+value['summary'][1:]
        resolved['hand_interactions'].append(value)
    return resolved
