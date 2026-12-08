"""Finite, evidence-bound composition of existing generic and specialist results.

No model dispatch or queue ownership. Policy entries authorize exact saved results,
not arbitrary model-selected code. Generic results remain independently queryable.
"""
import hashlib
import json
from graphlib import TopologicalSorter
from typing import Any

NODES = [
    ('source', 'Verify source match'),
    ('frames', 'Read saved frame data'),
    ('pose', 'Find body positions'),
    ('tracking', 'Follow each person'),
    ('clips', 'Make short clips'),
    ('actions', 'Identify actions (MMAction2)'),
    ('context', 'Gather what we already know'),
    ('generic', 'Describe each clip'),
    ('decision', 'Decide what extra detail is needed'),
    ('specific', 'Add the specific details'),
    ('save', 'Save clips and video summary'),
]
EDGES = [('source','frames'),('frames','pose'),('pose','tracking'),
         ('tracking','clips'),('clips','actions'),('source','context'),
         ('frames','context'),('tracking','context'),('actions','context'),
         ('context','generic'),('clips','generic'),('generic','decision'),
         ('decision','specific'),('generic','save'),('specific','save')]
IDENTITY = ('asset', 'source_version', 'source_sha256', 'binding_digest')
ROLES = {'batter','bowler','non_striker','wicketkeeper_candidate','fielder','umpire_candidate','unknown'}

def digest(value: Any) -> str:
    """Hash canonical JSON; original byte hashes are retained separately."""
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def require(ok: Any, reason: str) -> None:
    if not ok:
        raise ValueError(reason)

def json_equal(left: Any, right: Any) -> bool:
    """Allow JSONB number normalization, but never bool/number substitution."""
    if type(left) in (int,float) and type(right) in (int,float):
        return left == right
    if type(left) is not type(right):
        return False
    if isinstance(left,dict):
        return left.keys()==right.keys() and all(json_equal(left[k],right[k]) for k in left)
    if isinstance(left,list):
        return len(left)==len(right) and all(json_equal(a,b) for a,b in zip(left,right))
    return left==right

def validate_policy(policy: dict) -> None:
    require(policy.get('version') == 1 and policy.get('mode') == 'finite_saved_result_reuse', 'policy_mode')
    require(policy.get('new_model_calls') == 0, 'no_model_execution_authority')
    require(len({p['digest'] for p in policy['specialists']}) == len(policy['specialists']), 'duplicate_specialist')
    for profile in policy['specialists']:
        require(profile['capability'] == 'cricket_role_candidates' and profile['schema'] == 'rough-visibility-luna-1', 'unregistered_capability')
    graph={name:[] for name,_ in NODES}
    for source,target in EDGES:
        graph[target].append(source)
    tuple(TopologicalSorter(graph).static_order())

def gather(inp: dict, query: dict) -> dict:
    """Inventory exact supplied context; copied hints retain their weaker authority."""
    require(query['source_current'] is True, 'stale_generic_source')
    value=query['usable_result']
    require(value.get('schema')=='generic-rough-v1','unsupported_generic_profile')
    require(all(value[k] == inp[k] for k in IDENTITY), 'generic_source_binding')
    require([(s['id'],s['start'],s['end']) for s in value['scopes']] ==
            [(s['id'],s['start'],s['end']) for s in inp['scopes']], 'generic_scope_binding')
    ctx=inp['context']; reuse=inp['reuse']
    fields=[('previous_descriptions',inp['previous_ingest'],'inherited caption/path-size hints'),
            ('saved_location',ctx.get('saved_immich',[]),'existing metadata snapshot; not visual discovery'),
            ('saved_location_index',ctx.get('saved_locations',[]),'existing location index; inherited binding'),
            ('audio_transcript',inp.get('audio_segments',[]),'retained ASR; no verified speaker identity'),
            ('previous_reconciliations',ctx.get('saved_reconciliations',[]),'prior derived results; not independent corroboration'),
            ('previous_luna_captions',ctx.get('saved_luna_captions',[]),'prior derived captions'),
            ('human_context',ctx.get('user_context'),'user supplied; no model confidence'),
            ('native_face_links',inp['face_links'],'Immich person assignments scoped to the original video or retained frames; body links are same-frame candidates'),
            ('person_tracks',inp['track_map'],'video-local tracks; fragmentation/overlap retained'),
            ('saved_frames',inp['panels'],'exact retained sample hashes and timestamps'),
            ('saved_specialists',inp['specialist_enrichment'],'separate source-bound specialist layer')]
    items=[{'kind':kind,'state':'available' if data else 'unknown','value_digest':digest(data),
            'authority':authority,'count':len(data) if isinstance(data,(list,dict)) else int(bool(data))}
           for kind,data,authority in fields]
    items.append({'kind':'ocr','state':'unknown','count':None,'value_digest':None,
                  'authority':'No independently addressable OCR field supplied in this frozen packet; no claim of global absence.'})
    return {'items':items,'context_digest':digest(ctx),'input_digest':digest(inp),
            'generic_run':query['run'],'generic_original_sha256':query['projection_sha256'],
            'generic_usable_digest':digest(value),'coverage':inp['coverage'],
            'pose_observations':reuse['supported_pose_observations'],
            'gather_mode':'read and inventory retained context; no new extraction'}

def decide(inp: dict, query: dict, policy: dict, context: dict) -> list[dict]:
    """Select exact compatible saved specialist evidence after generic enrichment."""
    validate_policy(policy)
    require(context == gather(inp,query), 'context_replay')
    saved=inp['specialist_enrichment']['results']
    candidates=saved.get('reviewed_current',[]) if isinstance(saved,dict) else []
    profiles={p['digest']:p for p in policy['specialists']}; decisions=[]
    for scope in inp['scopes']:
        generic_scope=next(s for s in query['usable_result']['scopes'] if s['id']==scope['id'])
        selected=[];rejected=[];needs=[]
        for row in candidates:
            profile=profiles.get(row['digest']);ev=row['evidence']
            reason=None
            if profile is None: reason='specialist revision is not registered in this finite policy'
            elif not all(row[k] == inp[k] and ev[k] == inp[k] for k in IDENTITY):reason='specialist source or version differs'
            elif profile['evidence_digest'] != digest(ev):reason='specialist model, vocabulary, coverage or evidence changed'
            elif ev.get('schema') != profile['schema'] or ev.get('reviewed_role_candidates') is not True:reason='specialist result is not a reviewed compatible candidate profile'
            elif not all(c.get('role_candidate') in ROLES for c in ev['candidates']):reason='unsupported role vocabulary'
            times=[t for t in ev.get('coverage',{}).get('sample_seconds',[]) if scope['start'] <= t <= scope['end']]
            if reason:rejected.append({'digest':row['digest'],'reason':reason});continue
            # The actual generic-v1 contract deliberately excludes sport-specific roles.
            # Domain evidence comes from the exact-source reviewed context, never a
            # keyword in an unverified caption or an invented generic role.
            missing=['batter','bowler']
            needs.append({'capability':profile['capability'],'domain_basis':'exact-source independently reviewed cricket candidate evidence',
                          'domain_evidence_digest':digest(ev),'generic_profile':'generic-rough-v1',
                          'need_basis':'generic_schema_capability_gap: generic-v1 excludes cricket-specific roles',
                          'additional_roles_needed':missing,'generic_scope_digest':digest(generic_scope)})
            if not times:
                rejected.append({'digest':row['digest'],'reason':'no specialist witnesses inside this clip'});continue
            selected.append({'digest':row['digest'],'capability':profile['capability'],
                             'evidence_digest':digest(ev),'sample_seconds':times,
                             'coverage':'sampled observations only; no whole-clip role or clarity claim'})
        disposition='compatible_reuse' if selected else ('withheld_incompatible' if rejected else 'none_selected')
        decisions.append({'scope':scope['id'],'start':scope['start'],'end':scope['end'],
                          'disposition':disposition,'selected':selected,'withheld':rejected,
                          'needs':needs,
                          'reason':'Reuse independently reviewed cricket role candidates alongside the general description.' if selected else
                          'No compatible registered specialist evidence selected. General description remains available; this does not prove no other detail would be useful.',
                          'generic_run':query['run'],'generic_usable_digest':context['generic_usable_digest'],
                          'generic_scope_digest':digest(generic_scope),
                          'context_digest':context['context_digest'],'policy_digest':digest(policy),
                          'new_execution_requested':False})
    return decisions

def specialize(inp: dict, decisions: list[dict]) -> list[dict]:
    """Materialize additive pointers and exact in-scope observations, not new inference."""
    saved=inp['specialist_enrichment']['results'];rows=saved.get('reviewed_current',[]) if isinstance(saved,dict) else []
    by_id={r['digest']:r for r in rows};out=[]
    for decision in decisions:
        for selected in decision['selected']:
            ev=by_id[selected['digest']]['evidence']
            require(digest(ev)==selected['evidence_digest'],'specialist_evidence_binding')
            observations=[c for c in ev['candidates'] if decision['start'] <= c['seconds'] <= decision['end']]
            out.append({'scope':decision['scope'],'state':'reused','original_digest':selected['digest'],
                        'original_model_requested':ev['model_request'],'original_schema':ev['schema'],
                        'original_evidence_digest':selected['evidence_digest'],'observations':observations,
                        'unknowns':ev.get('unknowns',[]),'false_clear_risks':ev['false_clear_risks'],
                        'roles_admitted':False,'new_model_calls':0,'generic_overwritten':False})
    return out

def project(inp: dict, query: dict, policy: dict) -> dict:
    context=gather(inp,query);decisions=decide(inp,query,policy,context);specific=specialize(inp,decisions)
    stages=[{'id':ident,'label':label,'state':('verified' if ident=='source' else
               'completed' if ident=='frames' else 'reused' if ident in ('tracking','clips','generic') else
               ('reused' if inp['reuse']['supported_pose_observations'] else 'unavailable') if ident=='pose' else
               'unavailable' if ident=='actions' else 'completed' if ident in ('context','decision') else
               ('reused' if specific else 'skipped') if ident=='specific' else 'pending_publication')}
            for ident,label in NODES]
    return {'schema':'general-enrichment-stages-v1',**{k:inp[k] for k in IDENTITY},
            'context':context,'generic':{'run':query['run'],'original_sha256':query['projection_sha256'],
            'usable_digest':digest(query['usable_result']),'state':'reused','review_masks_preserved':True},
            'decisions':decisions,'specific_enrichment':specific,'stages':stages,
            'baseline_notes':{'actions':'No newly qualified MMAction2 action inference in this successor; retained pose observations do not prove action labels. Generic enrichment can proceed.',
                              'clips':'Existing baseline windows/cut fragments; not independently established semantic events.',
                              'tracking':'Reused video-local tracks; not confirmed physical or named identities.'},
            'policy_digest':digest(policy),'scale':False,'new_model_calls':0,'canonical_completion_credit':0}
