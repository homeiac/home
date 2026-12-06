"""Publish additive native identity evidence against existing typed summaries."""
import copy

from enrichment_repository import SCHEMA, digest, identifier

POLICY = ('Immich person assignments are scoped to their original video or retained frame. '
          'A verified person assignment alone does not establish a body-track match.')


def result_value(base: dict, links: list[dict]) -> dict:
    """Keep the published narrative and attach only identities supported in its scope."""
    value = copy.deepcopy(base)
    scope, shared = value['scope'], value['shared']
    previous = {face['face_id']: face for face in shared.get('native_face_links', [])}
    merged = {face_id: face for face_id, face in previous.items() if not face.get('person_id')}
    for face in links:
        if face['evidence_scope'] == 'original_video' and scope['id'] != 'video':
            continue
        if face['evidence_scope'] == 'retained_frame' and not scope['start'] <= face['time'] <= scope['end']:
            continue
        prior = previous.get(face['face_id'], {})
        same_sample = prior.get('sample_id') == face.get('sample_id') and prior.get('frame_asset') == face.get('frame_asset')
        link = {**prior, **face} if same_sample else dict(face)
        if same_sample:
            for key in ('observation_id','track','frame_index','association'):
                if prior.get(key) is not None:
                    link[key] = prior[key]
        merged[face['face_id']] = link
    shared['native_face_links'] = [merged[face_id] for face_id in sorted(merged)]
    shared['face_link_policy'] = POLICY
    for actor in scope.get('actors', []):
        for role in actor.get('roles', []):
            if 'face_links' in role:
                role['face_links'] = [merged[link['face_id']] for link in role['face_links']
                                      if link['face_id'] in merged
                                      and merged[link['face_id']].get('observation_id') == link.get('observation_id')]
    return value


def publish(db, repository, task: dict) -> dict:
    """Add a new immutable revision, with each new chunk depending on its saved original."""
    asset, payload = task['asset'], task['payload']
    db.execute("SET LOCAL lock_timeout='3s'")
    bindings = db.execute('''SELECT n.source_version,b.binding_digest
        FROM household_video_index.partition_data n
        JOIN household_video_index.provenance_data b USING(asset)
        WHERE n.asset=%s FOR NO KEY UPDATE OF n,b''',(asset,)).fetchone()
    if bindings != (payload['source_sha256'],payload['binding_digest']):
        raise ValueError('identity_backfill_source_changed')
    current = db.execute(f'''
        SELECT k.run,k.version_id::text,r.result
        FROM {SCHEMA}.enrichment_result_keys k
        JOIN {SCHEMA}.enrichment_runs e USING(run,video_id,version_id)
        JOIN {SCHEMA}.video_versions v USING(version_id)
        JOIN {SCHEMA}.model_results r USING(run,model,window_id)
        WHERE k.video_id=%s AND k.model='linked_generic_v1' AND k.scope_kind='video'
          AND v.source_sha256=%s AND v.binding_digest=%s
        ORDER BY e.committed_at DESC,k.run DESC LIMIT 1
    ''',(asset,payload['source_sha256'],payload['binding_digest'])).fetchone()
    if not current:
        raise ValueError('identity_backfill_no_current_summary')
    old_run, version, whole = current
    if old_run != payload['base_run']:
        return {'asset':asset,'status':'identity_summary_changed'}
    model = 'linked_generic_v1'
    run = 'general-' + task['id']
    rows = db.execute(f'''
        SELECT k.run,k.window_id,k.scope_kind,k.chunk_id::text,r.result,
          ARRAY(SELECT c.context_id::text FROM {SCHEMA}.result_context c
                JOIN {SCHEMA}.context_references ref USING(context_id)
                WHERE (c.run,c.model,c.window_id)=(k.run,k.model,k.window_id)
                  AND ref.kind<>'native_face_candidates' ORDER BY c.context_id)
        FROM {SCHEMA}.enrichment_result_keys k
        JOIN {SCHEMA}.model_results r USING(run,model,window_id)
        WHERE k.video_id=%s AND k.version_id=%s AND k.model=%s AND (
            k.run=%s OR EXISTS (
                SELECT 1 FROM {SCHEMA}.result_dependencies d
                WHERE (d.run,d.model,d.window_id)=(%s,%s,'video')
                  AND (d.parent_run,d.parent_model,d.parent_window)=(k.run,k.model,k.window_id)
                  AND k.scope_kind='chunk'))
        ORDER BY k.scope_kind,k.window_id,k.run
    ''',(asset,version,model,old_run,old_run,model)).fetchall()
    expected = {child['chunk_id']:child['run'] for child in whole.get('child_revisions', [])
                if child['status']=='complete'}
    children = {row[1]:row for row in rows if row[2]=='chunk'
                and (not expected or expected.get(row[1])==row[0])}
    if not expected.keys() <= children.keys():
        raise ValueError('identity_backfill_saved_child_missing')
    whole_row = next(row for row in rows if row[2]=='video' and row[0]==old_run)

    results, contexts, revisions = [], [], {}
    for previous_run,window,kind,chunk,base,inherited in [*children.values(),whole_row]:
        value = result_value(base,payload['face_links'])
        if kind == 'video':
            for child in value.get('child_revisions', []):
                if child['status']=='complete':
                    new_digest = revisions[child['chunk_id']]
                    child.update(run=run,result_digest=new_digest)
        else:
            revisions[window] = digest(value)
        face_links = value['shared']['native_face_links']
        record = run + '/' + window + '/native_face_candidates'
        context_id = identifier('context',[version,'native_face_candidates',record,digest(face_links)])
        contexts.append({'context_id':context_id,'video_id':asset,'version_id':version,
                         'kind':'native_face_candidates','authority':POLICY,'source_record_id':record,
                         'value_digest':digest(face_links),'reference':face_links,
                         'native_sample':None,'specialist_digest':None})
        parents = [{'run':previous_run,'model':model,'window_id':window}]
        if kind == 'video':
            parents.extend({'run':run,'model':model,'window_id':window_id} for window_id in children)
        results.append({'model':model,'window_id':window,'chunk_id':chunk,'scope_kind':kind,
                        'value':value,'contexts':[*inherited,context_id],'parents':parents})

    receipt = repository.publish({'run':run,'video_id':asset,'version_id':version,
        'source_sha256':payload['source_sha256'],'binding_digest':payload['binding_digest'],
        'parents':[],'chunks':[],'contexts':contexts,'results':results,
        'schema':'saved-native-identity-backfill-v1','new_model_calls':0,'scopes':len(results)})
    return {'asset':asset,'status':'identity_refreshed','publication':receipt}
