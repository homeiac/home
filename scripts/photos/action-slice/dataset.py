"""Freeze disjoint development/test sources and indexed-context input packages."""
from collections import Counter,defaultdict
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time
import os
import tempfile

from prepare import prepare,digest
from binding import verify


def weak_label(summary):
    """A sampling/reference proxy, explicitly not physical-action ground truth."""
    text=summary.lower()
    bowl=bool(re.search(r'\b(bowl(?:ing|er|ers)?|deliver(?:ing|y))\b',text)) and 'cricket' in text
    bat=bool(re.search(r'\b(batt?ing|batsman|batter|batting practice)\b',text)) and 'cricket' in text
    if bowl and bat:return 'unknown'
    if bowl and not bat:return 'cricket_bowling'
    if bat and not bowl:return 'cricket_batting_stroke'
    return 'other'


def freeze(db, state, output):
    """Match native source identity and preserve exact selected PG observations."""
    runtime=Path(json.loads((state/'relocation/source-closed.json').read_bytes())['runtime'])
    with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as native:
        jobs=native.execute("SELECT asset,source_version,source,bytes,evidence_manifest FROM jobs WHERE state IN ('complete','reused')").fetchall()
        native.row_factory=sqlite3.Row
        stages=[dict(r) for r in native.execute("SELECT * FROM temporal_stages WHERE stage='joints'")]
    by_path={(source.removeprefix('/external/gphotos/'),size):(asset,version,source,canonical) for asset,version,source,size,canonical in jobs}
    contexts=db.execute("""SELECT DISTINCT ON(path,size_bytes) path,size_bytes,summary,model,created_at
        FROM catalog.media_summaries WHERE status='ok' AND path ~* '\\.(mp4|mov|avi|m4v|mts|mkv)$'
        ORDER BY path,size_bytes,created_at DESC""").fetchall()
    pools=defaultdict(list);seen=set();inventory=Counter()
    for path,size,summary,model,created in contexts:
        if (path,size) not in by_path:continue
        asset,version,source,canonical=by_path[path,size]
        part=db.execute('SELECT source_version,manifest,payload_digest FROM household_video_index.partitions WHERE asset=%s',(asset,)).fetchone()
        if not part:inventory['no_pose_partition']+=1;continue
        content,manifest,payload_digest=part
        if content in seen:continue
        seen.add(content)
        label=weak_label(summary)
        # Keep positive action candidates and non-cricket motion counterexamples;
        # reject photos and purely unrelated static captions before any inference.
        if label=='other' and not re.search(r'cricket|danc|walking|running|waving|playing|exercise',summary,re.I):continue
        m=Path(manifest)
        if not m.is_file():inventory['manifest_not_local']+=1;continue
        raw=m.read_bytes();envelope=json.loads(raw);payload=envelope['payload']
        if envelope['sha256']!=payload_digest or hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()!=payload_digest or payload['source_sha256']!=content:
            raise ValueError('native_partition_manifest_binding')
        rows=db.execute("SELECT occurrence,sample,track,time,pts,time_base,origin_pts,binding,wrist_speed,landmarks FROM household_video_index.observations WHERE asset=%s ORDER BY track,time,occurrence",(asset,)).fetchall()
        columns=['occurrence','sample','track','time','pts','time_base','origin_pts','binding','wrist_speed','landmarks']
        records=[dict(zip(columns,values)) for values in rows]
        binding_digest=db.execute('SELECT binding_digest FROM household_video_index.provenance_data WHERE asset=%s',(asset,)).fetchone()
        payload,native_proof=verify({'asset':asset,'source_version':version,'evidence_manifest':canonical},stages,manifest,payload_digest,records,binding_digest[0] if binding_digest else None)
        groups=defaultdict(list)
        for r in records:groups[r['track']].append(r)
        if not groups:inventory['no_observations']+=1;continue
        target=max(groups,key=lambda track:sum(r['landmarks'] is not None and r['binding']=='unique_parent' for r in groups[track]))
        usable=[r for r in groups[target] if r['landmarks'] is not None and r['binding']=='unique_parent']
        if not usable:inventory['no_supported_pose']+=1;continue
        peak=max(usable,key=lambda r:r['wrist_speed'] if r['wrist_speed'] is not None else -1)
        # Existing indexed wrist movement proposes a window; it never labels it.
        prepped=prepare(groups[target],source_sha256=content,track=target,center=peak['time'])
        native_observations={r['id']:r for r in payload['observations']}
        for r in prepped['observations']:
            original=native_observations[r['occurrence']]
            if digest(original['landmarks'])!=r['original_landmarks_sha256']:raise ValueError('pg_native_pose_drift')
        case={'case_id':digest([content,target,prepped['window']]),'asset':asset,'source':source,
              'source_version':version,'source_sha256':content,'track':target,'prepared':prepped,
              'context':{'path':path,'size_bytes':size,'summary':summary,'model':model,'created_at':str(created),
                         'binding':'indexed_path_and_size_only_not_time_or_track_bound'},
              'source_evidence':{'manifest':manifest,'manifest_sha256':hashlib.sha256(raw).hexdigest(),
                                 'payload_sha256':payload_digest,'profile':payload.get('profile'),'current_native_binding':native_proof},
              'reference':{'label':label,'kind':'machine_caption_proxy','scope':'whole_source_coarse_action',
                           'independent_human_ground_truth':False,'producer':model}}
        pools[label].append(case);inventory['eligible']+=1
    cases=[]
    for label,values in sorted(pools.items()):
        # This proof-of-concept cohort size is an evaluation sample, not a worker
        # or library-processing limit. Selection is frozen before model outcomes.
        chosen=sorted(values,key=lambda r:r['source_sha256'])[:4]
        for i,case in enumerate(chosen):
            case['split']='development' if i<2 else 'test';cases.append(case)
    if not cases:raise ValueError('no_indexed_context_pose_intersection')
    sources={}
    for case in cases:
        prior=sources.setdefault(case['source_sha256'],case['split'])
        if prior!=case['split']:raise ValueError('source_leakage')
    result={'version':1,'frozen_at':time.time(),'cases':cases,'inventory':dict(inventory),
            'preparation_source':{name:hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() for name in ('prepare.py','dataset.py')},
            'splits':{s:[c['case_id'] for c in cases if c['split']==s] for s in ('development','test')},
            'training':{'local_weight_training':False,'local_training_sources':[],
                        'development_is_not_test':True,'pretraining_exact_corpus':'not_disclosed_by_model_card'},
            'accuracy_reference_limit':'Caption agreement only. These references cannot certify true per-person/window action accuracy.',
            'media_reads':0,'pose_extraction_calls':0,'reindex_operations':0}
    result['sha256']=digest(result)
    target=output/(result['sha256']+'.json');output.mkdir(parents=True,exist_ok=True)
    encoded=json.dumps(result,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
    if target.exists():
        if target.read_bytes()!=encoded:raise ValueError('frozen_dataset_changed')
    else:
        with tempfile.NamedTemporaryFile(dir=output,delete=False) as f:
            temporary=Path(f.name);f.write(encoded);f.flush();os.fsync(f.fileno())
        try:os.link(temporary,target)
        finally:temporary.unlink(missing_ok=True)
        directory=os.open(output,os.O_DIRECTORY)
        try:os.fsync(directory)
        finally:os.close(directory)
    return target,result
