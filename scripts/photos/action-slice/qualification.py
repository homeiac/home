"""Qualify retained input/output evidence without repeating model inference."""
import json
from pathlib import Path
import sqlite3
import time
from binding import verify
from prepare import digest,prepare


def qualify(data,state,db):
    runtime=Path(json.loads((state/'relocation/source-closed.json').read_bytes())['runtime']);checks=[]
    with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as native:
        native.row_factory=sqlite3.Row
        for c in data['cases']:
            job=native.execute("SELECT * FROM jobs WHERE asset=? AND source_version=? AND state IN ('complete','reused')",(c['asset'],c['source_version'])).fetchone()
            if job is None:raise ValueError('frozen_native_cohort_changed')
            stages=[dict(r) for r in native.execute("SELECT * FROM temporal_stages WHERE asset=? AND source_version=? AND stage='joints'",(c['asset'],c['source_version']))]
            part=db.execute('SELECT source_version,manifest,payload_digest FROM household_video_index.partitions WHERE asset=%s',(c['asset'],)).fetchone()
            if not part or part!=(c['source_sha256'],c['source_evidence']['manifest'],c['source_evidence']['payload_sha256']):raise ValueError('frozen_pg_partition_changed')
            columns=['occurrence','sample','track','time','pts','time_base','origin_pts','binding','wrist_speed','landmarks']
            rows=[dict(zip(columns,r)) for r in db.execute('SELECT '+','.join(columns)+' FROM household_video_index.observations WHERE asset=%s ORDER BY track,time,occurrence',(c['asset'],)).fetchall()]
            binding=db.execute('SELECT binding_digest FROM household_video_index.provenance_data WHERE asset=%s',(c['asset'],)).fetchone()
            payload,proof=verify(dict(job),stages,part[1],part[2],rows,binding[0] if binding else None)
            if payload['source_sha256']!=c['source_sha256']:raise ValueError('frozen_source_changed')
            prepared=prepare(rows,source_sha256=c['source_sha256'],track=c['track'],center=c['prepared']['window']['proposal_center'])
            if prepared!=c['prepared']:raise ValueError('frozen_preparation_changed')
            checks.append({'case_id':c['case_id'],'source_version':c['source_version'],'proof':proof,'prepared_sha256':prepared['sha256']})
    result={'dataset_sha256':data['sha256'],'observed':time.time(),'cases':checks,'qualified_cases':len(checks),
            'model_calls':0,'video_decodes':0,'reindex_operations':0,'context_binding':'path_size_only_not_content_version_time_or_track_verified'}
    result['sha256']=digest(result);return result
