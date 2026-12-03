"""Bind existing PG rows to current native stage and anonymous-track receipts."""
import hashlib
import json
from pathlib import Path
import re
import importlib.util
import sys
if importlib.util.find_spec('evidence_coverage') is None:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'daft-results'))

from evidence_coverage import envelope
from prepare import digest


def verify(job,stages,manifest,payload_digest,rows,binding_digest):
    """Reject stale versions and altered source/time/track semantics; read no pixels."""
    if manifest!=job['evidence_manifest']:raise ValueError('current_native_manifest_mismatch')
    selected=[s for s in stages if s['asset']==job['asset'] and s['source_version']==job['source_version'] and s['stage']=='joints' and s['reference']==manifest]
    if len(selected)!=1 or not re.fullmatch('[0-9a-f]{64}',selected[0]['digest'] or ''):raise ValueError('current_native_stage_binding')
    payload,proof=envelope(Path(manifest),selected[0]['digest'])
    if proof['payload_sha256']!=payload_digest:raise ValueError('pg_native_payload_binding')
    if 'b427c4355cf59deec16e624c5639d485e7bf1af1dd0106d7650519ce6350ce8c' not in payload['profile'].get('models',[]):raise ValueError('unqualified_pose_model')
    if not re.fullmatch('[0-9a-f]{64}',binding_digest or ''):raise ValueError('missing_track_binding_digest')
    paths=list(Path(manifest).parent.glob(payload['key']+'-actions*.json'))
    matches=[p for p in paths if hashlib.sha256(p.read_bytes()).hexdigest()==binding_digest]
    if len(matches)!=1:raise ValueError('track_binding_digest')
    action=json.loads(matches[0].read_bytes())
    if action['evidence_key']!=payload['key']:raise ValueError('track_evidence_key')
    observations={o['id']:o for o in payload['observations']};samples={s['id']:s for s in payload['samples']}
    bindings={b['occurrence']:b for b in action['bindings']}
    if len(bindings)!=len(action['bindings']) or set(bindings)!=set(observations) or len(rows)!=len(observations) or {r['occurrence'] for r in rows}!=set(observations):raise ValueError('native_occurrence_completeness')
    for r in rows:
        o=observations[r['occurrence']];s=samples[o['sample_id']];b=bindings[o['id']]
        expected={'sample':s['id'],'track':b['track_id'],'time':o['time'],'pts':s['pts'],'time_base':s['time_base'],'origin_pts':s['origin_pts'],'binding':b['state']}
        if s['source_sha256']!=payload['source_sha256'] or s['time']!=o['time'] or any(r[k]!=v for k,v in expected.items()):raise ValueError('pg_native_observation_binding')
        expected_points=o.get('landmarks') if b['state']=='unique_parent' else None
        actual=json.loads(r['landmarks']) if isinstance(r['landmarks'],str) else r['landmarks']
        if digest(actual)!=digest(expected_points):raise ValueError('pg_native_landmark_binding')
    return payload,{**proof,'native_stage':selected[0],'binding_path':str(matches[0]),'binding_sha256':binding_digest,'rows_verified':len(rows)}
