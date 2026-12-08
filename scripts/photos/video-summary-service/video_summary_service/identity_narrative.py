"""Bind anonymous visual wording to current named faces after visual inference."""
import re

SUBJECT = re.compile(r'\b(?:[Aa]|[Tt]he) (?:person|man|woman)\b(?!-)|^(?:Person|Man|Woman)\b(?!-)')
SCENE_SUBJECT = re.compile(r'(^|[.!?]\s+)((?:[Aa]|[Tt]he) (?:person|man|woman)\b(?!-)|(?:Person|Man|Woman)\b(?!-))')
GROUP_NUMBERS = dict(zip(('two','three','four','five','six','seven','eight','nine','ten',
    'eleven','twelve','thirteen','fourteen','fifteen','sixteen','seventeen','eighteen','nineteen','twenty'), range(2,21)))
GROUP_SUBJECT = re.compile(r'^(?:The )?(?:(?P<count>'+ '|'.join(GROUP_NUMBERS)
    +r'|[0-9]+) )?(?:people|persons|men|women)\b(?!-)', re.I)
COMPANION = re.compile(r'\b(beside|next to|alongside) the other person\b', re.I)


def named_companion(action: dict, resolved: dict) -> dict:
    """Resolve a spatial companion only from an exact, fully named two-body group.

    The actor and companion must be the same two people in every action frame.
    Video membership, another clip, or a third possible participant cannot bind
    this reference. Keep the original action and companion evidence auditable.
    """
    if not COMPANION.search(action['value']):return action
    frames=set(action['evidence_frames'])
    for field in ('description','activity'):
        claim=resolved.get(field,{})
        group=claim.get('identity_group',{})
        people=group.get('people',[])
        if (group.get('method')!='same_named_group_in_every_cited_frame'
            or len(people)!=2 or claim.get('binding_errors')
            or ('usable_confidence' in claim and claim['usable_confidence'] is None)
            or not frames or not frames<=set(group.get('evidence_frames',[]))):continue
        identities={p['person_id']:p['name'] for p in people}
        if len(identities)!=2 or identities.get(action['person_id'])!=action['name']:continue
        companion=next(p for p in people if p['person_id']!=action['person_id'])
        if not companion['name'].strip():continue
        links=[e for e in claim.get('identity_evidence',[]) if e['frame_index'] in frames]
        valid=True
        for frame in frames:
            bound=[e for e in links if e['frame_index']==frame]
            actor=[e for e in action['identity_evidence'] if e['frame_index']==frame]
            if (len({e['track'] for e in bound})!=2
                or {(e['person_id'],e['name']) for e in bound}!=set(identities.items())
                or any(len({e['person_id'] for e in bound if e['track']==t})!=1 for t in {e['track'] for e in bound})
                or not actor or any(e not in bound for e in actor)
                or len({(e['sample_id'],e['frame_sha256']) for e in bound})!=1):
                valid=False;break
        if not valid:continue
        return {**action,'value':COMPANION.sub(lambda m:m[1]+' '+companion['name'],action['value']),
                'original_value':action['value'],'companion_identity':{
                    **companion,'method':'only_other_named_body_in_every_action_frame',
                    'evidence_frames':action['evidence_frames'],
                    'identity_evidence':[e for e in links if e['person_id']==companion['person_id']]}}
    return action


def scope_links(item: dict, scope: dict) -> tuple[list[dict], dict]:
    """Return source-current, unambiguous face/body bindings and per-frame counts."""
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
    return links, counts


def named_group(value: dict, links: list[dict], counts: dict) -> dict | None:
    """Name a counted leading group only when every cited body is uniquely named."""
    text=value.get('value')
    match=GROUP_SUBJECT.match(text) if isinstance(text,str) else None
    evidence=value.get('evidence_frames',[])
    if not match or not evidence or value.get('binding_errors'):return None
    number=(match['count'] or '').lower()
    size=(int(number) if number.isdigit() else GROUP_NUMBERS[number]) if number else None
    if size is not None and size<2:return None
    group=None;selected=[]
    for frame in evidence:
        if size is None:size=counts.get(frame,0)
        if size<2:return None
        if counts.get(frame)!=size:return None
        bound=[link for link in links if link['frame_index']==frame]
        tracks={link['track'] for link in bound}
        if len(tracks)!=size:return None
        if any(len({link['person_id'] for link in bound if link['track']==track})!=1 for track in tracks):
            return None
        identities={link['person_id'] for link in bound}
        if len(identities)!=size or (group is not None and identities!=group):return None
        group=identities;selected.extend(bound)
    names={person:{link['name'] for link in selected if link['person_id']==person} for person in group}
    if any(len(values)!=1 or not next(iter(values)).strip() for values in names.values()):return None
    people=sorted(({'person_id':person,'name':next(iter(values))} for person,values in names.items()),
                  key=lambda person:(person['name'].casefold(),person['person_id']))
    labels=[person['name'] for person in people]
    subject=' and '.join(labels) if len(labels)==2 else ', '.join(labels[:-1])+', and '+labels[-1]
    return {**value,'value':subject+text[match.end():], 'original_value':text,
            'identity_evidence':selected,'identity_group':{
                'people':people,'evidence_frames':list(evidence),
                'method':'same_named_group_in_every_cited_frame'}}


def actor_narrative(resolved: dict) -> dict:
    """Use verified actor actions even when a scene cannot name its whole group.

    Keep scene wording separately: an unidentified companion or a camera cut is
    not a reason to suppress another actor's independently bound name/action.
    No free-text subject matching or identity propagation is performed here.
    """
    def usable(value: dict) -> bool:
        return (isinstance(value.get('value'),str) and value['value'].strip().lower() not in ('','unknown')
                and not value.get('binding_errors')
                and ('usable_confidence' not in value or value['usable_confidence'] is not None))

    actions=[];seen=set()
    for actor in resolved.get('actors',[]):
        value=actor.get('activity',{});evidence=value.get('identity_evidence',[])
        if not actor.get('name') or not usable(value) or not evidence:continue
        people={e['person_id'] for e in evidence}
        frames=set(value.get('evidence_frames',[]))
        if (len(people)!=1 or not frames or frames!={e['frame_index'] for e in evidence}
            or any(e['name']!=actor['name'] or e['track']!=actor['track'] for e in evidence)):continue
        key=(next(iter(people)),value['value'])
        if key in seen:continue
        seen.add(key)
        actions.append(named_companion({'person_id':key[0],'name':actor['name'],'track':actor['track'],
                        'value':value['value'],'evidence_frames':value['evidence_frames'],
                        'identity_evidence':evidence},resolved))
    description=resolved.get('description',{})
    if not actions:return dict(description)
    actions.sort(key=lambda a:(min(a['evidence_frames']),a['name'].casefold(),a['track']))
    pieces=[]
    if description.get('identity_evidence') and usable(description):
        pieces.append(description['value'])
    pieces.extend(a['value'] for a in actions if a['value'] not in pieces)
    if not description.get('identity_evidence'):
        unnamed=set()
        for actor in resolved.get('actors',[]):
            value=actor.get('activity',{})
            if actor.get('name') or not usable(value) or value['value'] in unnamed:continue
            unnamed.add(value['value'])
            pieces.append('Another participant: '+value['value'])
        setting=resolved.get('objects_setting',{})
        if usable(setting):pieces.append('Setting: '+setting['value'])
    return {'value':' '.join(pieces),'method':'verified_actor_actions_with_saved_context',
            'actor_actions':actions,'original_description':description,
            'scene_context':resolved.get('objects_setting',{})}


def video_narrative(resolved: dict, clips: list[dict], people: list[dict]) -> dict:
    """Lead with saved identities and collect already-bound actions across clips.

    Presence does not assign an action, imply co-presence in the same frame, or
    transfer an identity across tracks. Anonymous scene wording remains evidence
    in original_description; it does not replace available named evidence.
    """
    base=actor_narrative(resolved)
    if not people:return base
    known={p['person_id']:p['name'] for p in people}
    names=list(dict.fromkeys(known.values()))
    subject=' and '.join(names) if len(names)<=2 else ', '.join(names[:-1])+', and '+names[-1]
    description=resolved.get('description',{})
    named_description=(description.get('identity_evidence') and description.get('value') not in (None,'','unknown'))
    pieces=[description['value']] if named_description else []
    if not named_description or any(not re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',description['value']) for name in names):
        pieces.append(subject+(' appears' if len(names)==1 else ' appear')+' in this video.')
    actions=[];seen=set()
    for scope_id,scope in [('video',resolved),*((c.get('window','chunk'),c['identity_resolved']) for c in clips)]:
        for action in actor_narrative(scope).get('actor_actions',[]):
            if known.get(action['person_id'])!=action['name']:continue
            key=(action['person_id'],action['value'])
            if key in seen:continue
            seen.add(key);actions.append({**action,'source_scope':scope_id})
    pieces.extend(action['value'] for action in actions if action['value'] not in pieces)
    setting=resolved.get('objects_setting',{})
    if setting.get('value') not in (None,'','unknown') and not setting.get('binding_errors'):
        pieces.append('Setting: '+setting['value'])
    unattributed=[{'person_id':pid,'name':name} for pid,name in known.items()
                  if not any(a['person_id']==pid for a in actions)]
    return {'value':' '.join(pieces),'method':'saved_people_and_bound_clip_actions',
            'actor_actions':actions,'original_description':description,'scene_context':setting,
            'identified_people':[{'person_id':pid,'name':name} for pid,name in known.items()],
            'people_without_individually_bound_actions':unattributed}


def resolve_scope(item: dict, scope: dict) -> dict:
    """Resolve subjects using exact frame bindings; preserve original model claims."""
    links,counts=scope_links(item,scope)
    def identity(selected: list[dict]) -> dict | None:
        return selected[0] if selected and len({p['person_id'] for p in selected})==1 else None

    def claim(value: dict, track: str | None = None, action: bool = False) -> dict:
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
        if action and (value.get('binding_errors') or not evidence or any(
            not any(p['frame_index']==frame for p in selected) for frame in evidence)):
            person=None
        if person and isinstance(value.get('value'),str):
            # A track-scoped action can mention another person as its object.
            # Only its leading subject is attributable to this actor.
            if track is not None:
                match=SUBJECT.match(value['value'])
                result['value']=(person['name']+value['value'][match.end():]) if match else value['value']
                if action and not match and value['value'].strip() not in ('','unknown'):
                    result['value']=person['name']+': '+value['value']
            else:
                result['value']=SCENE_SUBJECT.sub(lambda match:match[1]+person['name'],value['value'])
            result['original_value']=value['value']
            result['identity_evidence']=selected
        return result

    resolved={key:claim(scope.get(key,{})) for key in ('description','activity','objects_setting')}
    for key in ('description','activity'):
        group=named_group(scope.get(key,{}),links,counts)
        if group:resolved[key]=group
    resolved['actor_identities']={}
    resolved['actors']=[]
    for actor in scope.get('actors',[]):
        selected=[p for p in links if p['track']==actor['track']]
        person=identity(selected)
        if person:resolved['actor_identities'][actor['track']]={
            'name':person['name'],'person_id':person['person_id'],'evidence':selected}
        resolved['actors'].append({**actor,
            **{key:claim(actor.get(key,{}),actor['track'],action=key=='activity') for key in ('appearance','activity','face_visibility')},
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
    resolved['narrative']=actor_narrative(resolved)
    return resolved
