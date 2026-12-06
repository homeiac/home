"""Build a rough packet from native evidence, without extracting media again."""
from collections import defaultdict
from functools import partial
import json
from pathlib import Path
import sqlite3

from rollout_contract import clip_plan, digest
from rollout_io import pin


def saved_mac_preparation(db, spec: dict) -> dict | None:
    """Reuse a committed Mac preparation over the identical native source."""
    row = db.execute('''
        SELECT o.evidence,o.host_root
        FROM household_video_action_evaluation.rough_outputs o
        JOIN household_video_action_evaluation.rough_tasks t ON t.id=o.task
        WHERE o.asset=%s AND o.source_version=%s AND o.source_sha256=%s
          AND o.binding_digest=%s AND t.kind='prepare' AND t.status='complete'
          AND t.result_digest=o.digest
        ORDER BY o.observed DESC LIMIT 1''',
        tuple(spec[key] for key in ('asset','source_version','source_sha256','binding_digest'))).fetchone()
    if not row:
        return None
    evidence, root = row
    path = Path(root) / 'prepared.json'
    if pin(path) != evidence['preparation']:
        raise ValueError('saved_mac_preparation_digest')
    value = json.loads(path.read_bytes())
    for name in ('asset','source_version','source_sha256','binding_digest'):
        if value[name] != spec[name]:
            raise ValueError('saved_mac_preparation_owner')
    expected = [(s['id'], s['sha256'], s['pts'], s['time_base'], s['origin_pts'], s['geometry'])
                for s in spec['samples']]
    actual = [(s['id'], s['sha256'], s['pts'], s['time_base'], s['origin_pts'], s['geometry'])
              for s in value['samples']]
    if actual != expected:
        raise ValueError('saved_mac_preparation_samples')
    return {'evidence': value, 'digest': evidence['preparation']}


def saved_context(spec: dict, connection, *, include_original_faces: bool = False) -> tuple[dict, dict, list]:
    """Match saved caption and audio jobs using the existing hint-only rule."""
    path, _, size, *_ = json.loads(spec['source_version'])
    suffix = path.removeprefix('/external/gphotos/')
    ledger = Path('/local-3TB-backup/photo-enrichment/audio-story/ledger.sqlite3')
    captions, audio, segments, matched_paths = [], [], [], []
    if ledger.is_file():
        with sqlite3.connect(ledger.as_uri() + '?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA query_only=ON')
            for row in db.execute('''SELECT id,path,aliases,visual_summary,visual_source,
                                    visual_hash,audio_state,transcript,audio_hash,language
                                    FROM jobs WHERE size_bytes=? AND visual_summary IS NOT NULL
                                    ORDER BY id''', (size,)):
                value = dict(row)
                paths = [value['path'], *json.loads(value['aliases'] or '[]')]
                if not any(p and (p == suffix or p.endswith('/' + suffix)) for p in paths):
                    continue
                matched_paths.extend(paths)
                captions.append({k: value[k] for k in ('id','visual_summary','visual_source','visual_hash')})
                audio.append({k: value[k] for k in ('id','audio_state','audio_hash','language')})
                if value['audio_state'] == 'speech':
                    for index, item in enumerate(json.loads(value['transcript'] or '[]')):
                        segments.append({**item, 'id': f"a{len(audio)-1}-s{index}",
                                         'source_job': value['id'], 'audio_hash': value['audio_hash'],
                                         'binding': 'saved_transcript_path_alias_size_hint',
                                         'speaker_track': None})
    previous = {'captions': captions, 'binding': 'path_alias_and_size_only',
                'keyframes': {'reused_retained_samples': len(spec['samples'])}}
    from general_location_context import load, read_asset_location
    location=load(connection,spec,matched_paths,metadata_reader=partial(
        read_asset_location,include_original_faces=include_original_faces))
    context = {'asset': spec['asset'], 'saved_audio': audio, **location,
               'saved_reconciliations': [], 'saved_luna_captions': [],
               'user_context': None, 'binding': 'saved audio matched by path or alias and size',
               'availability': {**location['availability'],
                                'audio': 'matched' if audio else 'no_matching_saved_audio'}}
    return previous, context, segments


def build(db, spec: dict) -> dict:
    """Reuse exact native person observations and compatible current track evidence."""
    from contracts import retained_pose

    identity_keys = ('asset', 'source_version', 'source_sha256', 'binding_digest')
    identity = {key: spec[key] for key in identity_keys}
    asset, version = spec['asset'], spec['source_version']
    actions = [row[0] for row in db.execute(
        'SELECT to_jsonb(r) FROM household_video_current_actions r WHERE asset=%s', (asset,)
    ).fetchall()]
    saved = next((row for row in actions if all(row.get(k) == spec[k] for k in identity_keys)), None)
    preparation = saved_mac_preparation(db, spec) if not saved else None
    saved = saved or preparation
    by_sample = defaultdict(list)
    frames, panels, track_map = [], [], {}
    samples = {s['id']: s for s in spec['samples']}
    native_rows = {row['id']: row for row in spec['observations']}
    for row in saved['evidence']['observations'] if saved else spec['observations']:
        sample = samples.get(row['sample_id'])
        if sample is None or row['time'] != sample['time']:
            raise ValueError('native_observation_sample')
        if preparation:
            original = native_rows.get(row['native_observation_id'])
            if original is None or any(row[k] != original[k] for k in ('sample_id','box')):
                raise ValueError('saved_mac_preparation_observation')
            row = {**row, 'id': original['id']}
        elif saved and (row['frame_sha256'] != sample['sha256'] or
                        any(row[k] != sample[k] for k in ('pts','time_base','origin_pts','geometry'))):
            raise ValueError('saved_track_sample')
        by_sample[sample['id']].append(row)
    for index, sample in enumerate(samples.values()):
        rows = by_sample[sample['id']]
        scene = rows[0]['scene'] if saved and rows else frames[-1]['scene'] if frames else 0
        frames.append({**sample, 'frame_index': index, 'scene': scene})
        observations = []
        for row in rows:
            source_track = row['track'] if saved else 'single-observation-' + row['id']
            label = track_map.setdefault(source_track, f'T{len(track_map)+1}')
            pose = retained_pose(row) if not saved else None
            observations.append({**row, **(pose or {}), 'frame_index': index,
                                 'source_track': source_track, 'track': label})
        panels.append({'frame_index':index,'sample':frames[-1], 'observations': observations})
    clips = clip_plan(frames)
    witnesses = sorted({i for clip in clips for i in clip['witnesses']})
    scopes = [{'id':'video','start':frames[0]['time'],'end':frames[-1]['time'],
               'frame_indices':witnesses,'kind':'contains_sampled_evidence'}]
    scopes.extend({'id':clip['scope'],'start':clip['start'],'end':clip['end'],
                   'frame_indices':clip['witnesses'],'retained_frame_indices':clip['frame_indices'],
                   'kind':'baseline_chunk'} for clip in clips)
    selected = [panels[i] for i in witnesses]
    panels_by_sample = {panel['sample']['id']: panel for panel in panels}
    identities={}
    if db.execute("SELECT to_regclass('public.household_video_native_face_identity_current') IS NOT NULL").fetchone()[0]:
        identities={str(face):(str(person) if person else None,revision) for face,person,revision in db.execute(
            'SELECT face_id,person_id,identity_digest FROM household_video_native_face_identity_current WHERE asset=%s AND source_version=%s',
            (asset,version)).fetchall()}
    faces = []
    for face, receipt, observed in db.execute('''
        SELECT evidence,receipt_sha256,observed FROM household_video_native_faces
        WHERE asset=%s AND source_version=%s ORDER BY face_id''', (asset,version)).fetchall():
        person_revision=identities.get(face['face_id'])
        if person_revision is not None:
            face={**face,'person_id':person_revision[0],
                  'identity_status':'native_person_reference' if person_revision[0] else 'unresolved'}
        panel = panels_by_sample.get(face['sample_id'])
        if panel is None:
            continue
        sample = panel['sample']
        if (face['frame_sha256'] != sample['sha256'] or face['source_sha256'] != spec['source_sha256']
                or any(face[k] != sample[k] for k in ('pts','time_base','origin_pts','geometry','time'))):
            raise ValueError('native_face_sample')
        l,t,r,b = face['box']
        width,height = sample['geometry']['output']
        if not (0 <= l < r <= width and 0 <= t < b <= height):
            continue
        matches = [row for row in panel['observations'] if
                   row['box'][0] <= l < r <= row['box'][2] and row['box'][1] <= t < b <= row['box'][3]]
        actor = matches[0] if len(matches) == 1 and panel['frame_index'] in witnesses else None
        faces.append({'observation_id':actor['id'] if actor else None,
                      'track':actor['track'] if actor else None,'frame_index':panel['frame_index'],
                      'sample_id':face['sample_id'],'face_id':face['face_id'],'person_id':face['person_id'],
                      'frame_asset':face['frame_asset'],'native_receipt_sha256':receipt,
                      'native_observed':observed,'evidence_scope':'retained_frame',
                      'association':'candidate_unique_same_frame_containment' if actor else 'none',
                      'native_identity_revision':person_revision[1] if person_revision else None,
                      'association_confidence':None,'identity_confidence':None,
                      'native_identity_state':face['identity_status']})
    specialist = [row[0] for row in db.execute('''
        SELECT to_jsonb(r) FROM household_video_action_evaluation.current_rough_visibility r
        WHERE asset=%s AND source_sha256=%s AND binding_digest=%s''',
        (asset,spec['source_sha256'],spec['binding_digest'])).fetchall()]
    previous, context, segments = saved_context(spec, db, include_original_faces=True)
    original_faces = context.pop('original_faces', None)
    context['availability']['original_face_links'] = (
        'available' if original_faces else 'no_person_assignments' if original_faces == [] else 'read_error')
    for face in original_faces or []:
        faces.append({**face,'frame_asset':None,'original_asset':asset,'frame_index':None,
                      'observation_id':None,'track':None,'evidence_scope':'original_video',
                      'association':'none','native_identity_state':'native_person_reference'})
    return {**identity, 'native_input_sha256':digest(spec), 'scopes':scopes,'panels':selected,
            'images':[], 'track_map':{v:k for k,v in track_map.items()},
            'tracking':{'method':('reused_committed_mac_preparation' if preparation else
                                  'reused_current_action_observations' if saved else 'single_frame_only'),
                        'digest':saved['digest'] if saved else None,'no_new_pose_calls':True},
            'face_links':faces, 'face_link_policy':'Immich person assignments are scoped to their original asset or retained frame. Body association requires unique same-frame containment.',
            'previous_ingest':previous, 'context':context, 'audio_segments':segments,
            'specialist_enrichment':{'mode':'additive_reuse','results':{'reviewed_current':specialist},
                                     'no_generic_overwrite':True},
            'reuse':{'retained_frames':len(frames),'observations':sum(map(len,by_sample.values())),
                     'supported_pose_observations':sum(
                         bool(row.get('xy')) and any(score > 0 for score in (row.get('scores') or []))
                         for panel in panels for row in panel['observations']),
                     'new_pose_calls':0,'new_face_calls':0,'role_only_calls':0,
                     'new_transcription_calls':0,'saved_transcript_segments':len(segments)},
            'coverage':spec['coverage']}
