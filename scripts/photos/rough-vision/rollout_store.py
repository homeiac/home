"""Piglet-owned rough component queue and immutable results in the existing PG index.

Never claim or reset native source/action/face jobs. Workers receive fenced tasks;
all scope, retry and completion decisions remain on the server.
"""
import base64
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import nullcontext
from rollout_contract import digest,encoded,project,clip_plan,schema,PROMPT

BASE=Path('/var/lib/household-video/coordinator-v1')
SCOPE=BASE/'mmaction2-library/qualification/reviews/a7a5b01cdd90fed82f5630c49cb0e43e5bc6e9435a1747dd1d18ff82257b6cf3/cricket-scope.json'
SCHEMA='household_video_action_evaluation'
CLOCK=None

def span(name,**attrs):
    if not CLOCK:return nullcontext()
    from opentelemetry import trace
    # Intake and metrics scans have no operation context; do not create thousands
    # of unrelated root traces for their individual SQL statements.
    if not name.startswith('coordinator.') and not trace.get_current_span().get_span_context().is_valid:return nullcontext()
    return CLOCK.span(name,**attrs)

class TracedConnection:
    def __init__(self,db):self.db=db
    def __enter__(self):self.db.__enter__();return self
    def __exit__(self,*args):
        with span('database.transaction_commit_and_close' if args[0] is None else 'database.rollback_and_close'):
            return self.db.__exit__(*args)
    def execute(self,query,*args,**kwargs):
        with span('database.statement',db_operation=query.strip().split()[0]):return self.db.execute(query,*args,**kwargs)
    def cursor(self,*args,**kwargs):return self.db.cursor(*args,**kwargs)
    def commit(self):
        with span('database.commit'):return self.db.commit()

def native():
    unit=subprocess.check_output(['systemctl','show','household-mmaction-library','-p','ExecStart'],text=True)
    code=re.search(r'/usr/bin/python3 (\S+)/library.py',unit)[1];sys.path.insert(0,code)
    from source_inputs import database,native_snapshot
    def connect():
        with span('database.connect'):return TracedConnection(database())
    return connect,native_snapshot

def seal(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if path.exists():
        if path.is_symlink() or path.read_bytes()!=raw:raise ValueError('immutable_conflict')
        return hashlib.sha256(raw).hexdigest()
    fd,tmp=tempfile.mkstemp(prefix='.prepare-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        try:os.link(tmp,path)
        except FileExistsError:
            if path.is_symlink() or path.read_bytes()!=raw:raise ValueError('immutable_conflict')
        fd=os.open(path.parent,os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:os.unlink(tmp)
    return hashlib.sha256(raw).hexdigest()

def setup(db):
    db.execute(f'''CREATE TABLE IF NOT EXISTS {SCHEMA}.rough_campaign_sources(
        profile text NOT NULL, asset text NOT NULL, source_version text,source_sha256 text,binding_digest text,
        status text NOT NULL,reason text,updated double precision NOT NULL,PRIMARY KEY(profile,asset))''')
    db.execute(f'''CREATE TABLE IF NOT EXISTS {SCHEMA}.rough_tasks(
        id text PRIMARY KEY,profile text NOT NULL,asset text NOT NULL,kind text NOT NULL,scope text NOT NULL,
        payload jsonb NOT NULL,status text NOT NULL,attempt integer NOT NULL DEFAULT 0,owner text,lease text,
        deadline double precision,queued double precision NOT NULL,updated double precision NOT NULL,
        result_digest text,reason text,UNIQUE(profile,asset,kind,scope))''')
    db.execute(f'''CREATE TABLE IF NOT EXISTS {SCHEMA}.rough_attempts(
        lease text PRIMARY KEY,task text NOT NULL REFERENCES {SCHEMA}.rough_tasks(id),owner text NOT NULL,
        started double precision NOT NULL,updated double precision NOT NULL,status text NOT NULL,receipt jsonb)''')
    db.execute(f'''CREATE TABLE IF NOT EXISTS {SCHEMA}.rough_outputs(
        digest text PRIMARY KEY,task text NOT NULL REFERENCES {SCHEMA}.rough_tasks(id),profile text NOT NULL,
        asset text NOT NULL,scope text NOT NULL,source_version text NOT NULL,source_sha256 text NOT NULL,
        binding_digest text NOT NULL,evidence jsonb NOT NULL,host_root text NOT NULL,observed double precision NOT NULL)''')
    db.execute(f'''CREATE OR REPLACE VIEW {SCHEMA}.current_rough_campaign_outputs AS
        SELECT r.* FROM {SCHEMA}.rough_outputs r JOIN {SCHEMA}.rough_tasks t ON t.id=r.task AND t.result_digest=r.digest
        JOIN household_video_index.partitions p ON p.asset=r.asset AND p.source_version=r.source_sha256
        JOIN household_video_index.provenance_data v ON v.asset=r.asset AND v.binding_digest=r.binding_digest
        WHERE t.status='complete' ''')

def task(db,profile,asset,kind,scope,payload):
    if kind=='video' and CLOCK:
        # Admission follows this video's terminal clips; the worker continues
        # this source trace even after the short admission span has ended.
        with span('coordinator.video_summary_admission',carrier=payload.get('trace_context'),scope=scope):
            return insert_task(db,profile,asset,kind,scope,{**payload,'trace_context':CLOCK.carrier()})
    return insert_task(db,profile,asset,kind,scope,payload)

def insert_task(db,profile,asset,kind,scope,payload):
    key=digest({'profile':profile,'asset':asset,'kind':kind,'scope':scope})
    db.execute(f'''INSERT INTO {SCHEMA}.rough_tasks(id,profile,asset,kind,scope,payload,status,queued,updated)
        VALUES(%s,%s,%s,%s,%s,%s::jsonb,'pending',%s,%s) ON CONFLICT(id) DO NOTHING''',
        (key,profile,asset,kind,scope,json.dumps(payload),time.time(),time.time()))
    return key

def source_spec(job,stages,profile,db):
    if job['state'] not in ('complete','reused'):raise ValueError('native_'+job['state'])
    path=Path(job.get('evidence_manifest') or '')
    if not path.is_file():raise ValueError('missing_manifest_custody')
    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest()
    if len([s for s in stages if s['reference']==str(path) and s['digest']==sha])!=1:raise ValueError('native_stage_binding')
    env=json.loads(raw);payload=env['payload']
    if digest(payload)!=env['sha256']:raise ValueError('native_payload_digest')
    source=payload['source_sha256']
    if job.get('source_content_sha256') and job['source_content_sha256']!=source:raise ValueError('source_digest')
    row=db.execute('SELECT p.source_version,p.payload_digest,v.binding_digest FROM household_video_index.partitions p JOIN household_video_index.provenance_data v USING(asset) WHERE p.asset=%s',(job['asset'],)).fetchone()
    if not row or row[:2]!=(source,env['sha256']):raise ValueError('native_pg_binding_not_ready')
    from contracts import validate_samples
    samples=payload['samples'];validate_samples(samples,source)
    return {'asset':job['asset'],'source_version':job['source_version'],'source_sha256':source,'profile':profile,
        'manifest_path':str(path),'manifest_sha256':sha,'payload_digest':env['sha256'],'binding_digest':row[2],
        'samples':[{**s,'retained_path':str((path.parent/s['file']).resolve()),'file':f'frames/{i:08d}.jpg'} for i,s in enumerate(samples)],
        'observations':payload.get('observations',[]),'coverage':{'samples':len(samples),'duration_ms':job.get('duration_ms'),
            'first_seconds':samples[0]['time'],'last_seconds':samples[-1]['time'],'basis':'all native retained samples',
            'gaps_over_750ms':[{'start':a['time'],'end':b['time']} for a,b in zip(samples,samples[1:]) if b['time']-a['time']>.75],
            'dense':False,'unsampled_time':'unknown'}}

def refresh(root,profile):
    database,snapshot=native();jobs,stages=snapshot();lookup={j['asset']:j for j in jobs}
    raw=SCOPE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='59011ab384c977e2c4ac6fac03e0404c211f1d38a493df72a2a674ab36239c69':raise ValueError('scope_pin')
    members=json.loads(raw)['members'];ids=[x if isinstance(x,str) else x.get('asset',x.get('id')) for x in members]
    if len(ids)!=633 or len(set(ids))!=633:raise ValueError('scope633')
    with database() as db:
        setup(db)
        # Publish the complete inventory before slower source-custody reads.
        for asset in ids:
            job=lookup.get(asset)
            db.execute(f'''INSERT INTO {SCHEMA}.rough_campaign_sources VALUES(%s,%s,%s,NULL,NULL,'pending','intake_not_checked',%s)
                ON CONFLICT(profile,asset) DO NOTHING''',(profile,asset,job['source_version'] if job else None,time.time()))
        db.commit()
        for asset in ids:
            old=db.execute(f'SELECT status,source_version,source_sha256,binding_digest FROM {SCHEMA}.rough_campaign_sources WHERE profile=%s AND asset=%s',(profile,asset)).fetchone()
            current=lookup.get(asset)
            current_pg=db.execute('SELECT p.source_version,v.binding_digest FROM household_video_index.partitions p JOIN household_video_index.provenance_data v USING(asset) WHERE p.asset=%s',(asset,)).fetchone()
            if old and old[2] and (not current or current['source_version']!=old[1] or current_pg!=old[2:]):
                db.execute(f"UPDATE {SCHEMA}.rough_campaign_sources SET status='superseded',reason='current_source_changed_new_revision_required',updated=%s WHERE profile=%s AND asset=%s",(time.time(),profile,asset))
                db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='superseded',reason='current_source_changed',updated=%s WHERE profile=%s AND asset=%s AND status IN ('pending','running','reconciliation_required')",(time.time(),profile,asset))
                db.commit()
                continue
            if old and old[0] not in ('blocked','pending'):continue
            job=lookup.get(asset);spec=None;reason=None
            try:
                if not job:raise ValueError('native_job_missing')
                spec=source_spec(job,stages.get((asset,job['source_version']),[]),profile,db)
            except (ValueError,FileNotFoundError) as exc:reason=str(exc)
            state='pending' if spec else 'blocked'
            db.execute(f'''INSERT INTO {SCHEMA}.rough_campaign_sources VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT(profile,asset) DO UPDATE SET status=excluded.status,reason=excluded.reason,updated=excluded.updated,
                source_version=excluded.source_version,source_sha256=excluded.source_sha256,binding_digest=excluded.binding_digest''',
                (profile,asset,job['source_version'] if job else None,spec['source_sha256'] if spec else None,spec['binding_digest'] if spec else None,state,reason,time.time()))
            if spec:
                path=root/'sources'/asset/(digest(spec)+'.json');seal(path,encoded(spec))
                task(db,profile,asset,'prepare','source',{'input':str(path),'input_sha256':digest(spec)})
            db.commit()  # One source becomes claimable without waiting for 632 siblings.
        # Expiry is ambiguous execution, not permission to duplicate a provider call.
        db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='reconciliation_required',reason='lease_expired_execution_unknown',updated=%s WHERE profile=%s AND status='running' AND deadline<%s",(time.time(),profile,time.time()))
    return status(profile)

def joins(root,profile):
    """Only a video's own terminal clips unlock its summary; siblings are independent."""
    database,_=native()
    with database() as db:
        assets=db.execute(f"SELECT asset FROM {SCHEMA}.rough_campaign_sources WHERE profile=%s AND status='running'",(profile,)).fetchall()
        for (asset,) in assets:
            counts=db.execute(f'SELECT kind,status,count(*) FROM {SCHEMA}.rough_tasks WHERE profile=%s AND asset=%s GROUP BY 1,2',(profile,asset)).fetchall()
            by={(k,s):n for k,s,n in counts}
            if by.get(('prepare','failed'),0):
                db.execute(f"UPDATE {SCHEMA}.rough_campaign_sources SET status='failed',reason='preparation_failed',updated=%s WHERE profile=%s AND asset=%s",(time.time(),profile,asset));continue
            if by.get(('prepare','complete'),0)!=1:continue
            if any(n for k,s,n in counts if k=='enrich' and s not in ('complete','failed')):continue
            if not any(k=='video' for k,s,n in counts):
                t=db.execute(f"SELECT payload FROM {SCHEMA}.rough_tasks WHERE profile=%s AND asset=%s AND kind='prepare'",(profile,asset)).fetchone()[0]
                spec=json.loads(Path(t['input']).read_bytes())
                saved=db.execute(f'''SELECT r.host_root FROM {SCHEMA}.rough_outputs r JOIN {SCHEMA}.rough_tasks t ON t.id=r.task AND t.result_digest=r.digest
                    WHERE r.profile=%s AND r.asset=%s AND t.kind='prepare' ''',(profile,asset)).fetchone()
                prepared=json.loads((Path(saved[0])/'prepared.json').read_bytes())
                tracks=sorted({x['track'] for x in prepared['observations']})
                summaries=db.execute(f'''SELECT t.scope,t.status,r.evidence FROM {SCHEMA}.rough_tasks t
                    LEFT JOIN {SCHEMA}.rough_outputs r ON r.digest=t.result_digest
                    WHERE t.profile=%s AND t.asset=%s AND t.kind='enrich' ORDER BY t.scope''',(profile,asset)).fetchall()
                batches=[tracks[i:i+6] for i in range(0,len(tracks),6)] or [[]]
                for n,actors in enumerate(batches):
                    frames=set()
                    for track in actors:
                        seen=[r['frame_index'] for r in prepared['observations'] if r['track']==track]
                        frames.update(seen[i] for i in (0,len(seen)//2,len(seen)-1))
                    if not frames and prepared['samples']:frames={0,len(prepared['samples'])-1}
                    panels=[{'frame_index':i,'sample':prepared['samples'][i],'observations':[r for r in prepared['observations'] if r['frame_index']==i]} for i in sorted(frames)]
                    hints=[]
                    for scope,state,evidence in summaries:
                        claims=[]
                        if evidence:
                            for a in evidence['actors']:
                                if a['track'] in actors:
                                    claims.append({'track':a['track'],'claims':{k:{'value':v['value'],'confidence':v['usable_confidence'],
                                        'evidence_frames':v['evidence_frames'],'binding_status':v['binding_status'],'uncertainty':v['uncertainty']} for k,v in a['claims'].items()}})
                        hints.append({'scope':scope,'status':state,'actors':claims})
                    scope=f'video-actors{n:03d}'
                    inp={**{k:spec[k] for k in ('asset','source_version','source_sha256','binding_digest','profile')},'scope':scope,
                        'start':spec['samples'][0]['time'],'end':spec['samples'][-1]['time'],'tracks':actors,'panels':panels,
                        'coverage':spec['coverage'],'clip_summaries':hints,'trace_context':prepared.get('trace_context',{}),
                        'summary_basis':'joint assessment of directly supplied witnesses and candidate clip outputs; no calibrated probability or continuous visibility claim'}
                    path=root/'inputs'/(digest(inp)+'.json');seal(path,encoded(inp))
                    task(db,profile,asset,'video',scope,{'input':str(path),'input_sha256':digest(inp),'trace_context':prepared.get('trace_context',{})})
            elif not any(n for k,s,n in counts if s not in ('complete','failed')):
                state='partial' if any(s=='failed' and n for k,s,n in counts) else 'complete'
                db.execute(f'UPDATE {SCHEMA}.rough_campaign_sources SET status=%s,updated=%s WHERE profile=%s AND asset=%s',(state,time.time(),profile,asset))

def write_metrics(root,profile):
    """Native unique-source accounting; missing measured rate means unavailable ETA."""
    data=status(profile);database,_=native();now=time.time()
    lines=[]
    def metric(name,value,**labels):
        fields={"profile":profile[:16],**labels};text=','.join(f'{k}={json.dumps(str(v))}' for k,v in sorted(fields.items()))
        lines.append(f'household_rough_{name}{{{text}}} {value}')
    for state in ('pending','running','blocked','complete','partial','failed','superseded'):
        metric('sources',dict(data['sources']).get(state,0),state=state)
    metric('scope',633);metric('observed_timestamp_seconds',now)
    if data['last_durable_progress'] is not None:metric('last_progress_timestamp_seconds',data['last_durable_progress'])
    for kind,state,count in data['tasks']:metric('tasks',count,kind=kind,state=state)
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        rows=db.execute(f'''SELECT t.kind,a.owner,count(*),count(*) FILTER(WHERE r.observed>%s)
            FROM {SCHEMA}.rough_outputs r JOIN {SCHEMA}.rough_tasks t ON t.id=r.task AND t.result_digest=r.digest
            JOIN {SCHEMA}.rough_attempts a ON a.lease=t.lease WHERE r.profile=%s GROUP BY 1,2''',(now-900,profile)).fetchall()
    for kind,owner,total,recent in rows:
        backend='mac/mps' if kind=='prepare' else 'chatgpt/luna'
        metric('saved',total,kind=kind,backend=backend,worker=owner)
        metric('saved_per_minute',recent/15,kind=kind,backend=backend,worker=owner,window_seconds=900)
    for owner,kind,count,stamp in data['workers']:
        metric('active',count,worker=owner,kind=kind);metric('worker_timestamp_seconds',stamp,worker=owner,kind=kind)
    output=Path('/var/lib/prometheus/node-exporter/household_rough.prom')
    if not output.parent.is_dir():raise ValueError('textfile_collector_missing')
    temporary=output.with_suffix('.partial');temporary.write_text('\n'.join(lines)+'\n');temporary.chmod(0o644);temporary.replace(output)
    (root/'status.json').write_text(json.dumps(data,indent=2))
    return data

def status(profile):
    database,_=native()
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        sources=db.execute(f'SELECT status,count(*) FROM {SCHEMA}.rough_campaign_sources WHERE profile=%s GROUP BY 1',(profile,)).fetchall()
        tasks=db.execute(f'SELECT kind,status,count(*) FROM {SCHEMA}.rough_tasks WHERE profile=%s GROUP BY 1,2',(profile,)).fetchall()
        last=db.execute(f'SELECT max(observed),count(*) FROM {SCHEMA}.rough_outputs WHERE profile=%s',(profile,)).fetchone()
        active=db.execute(f"SELECT owner,kind,count(*),max(updated) FROM {SCHEMA}.rough_tasks WHERE profile=%s AND status='running' GROUP BY 1,2",(profile,)).fetchall()
    return {'profile':profile,'sources':sources,'tasks':tasks,'last_durable_progress':last[0],'outputs':last[1],'workers':active,'observed':time.time(),'scope':633}

def fence(db,t):
    source=db.execute(f'SELECT source_version,source_sha256,binding_digest FROM {SCHEMA}.rough_campaign_sources WHERE profile=%s AND asset=%s',(t['profile'],t['asset'])).fetchone()
    row=db.execute('SELECT p.source_version,v.binding_digest FROM household_video_index.partitions p JOIN household_video_index.provenance_data v USING(asset) WHERE p.asset=%s',(t['asset'],)).fetchone()
    if not source or row!=source[1:]:raise ValueError('current_source_fence')
    return source

def locked(db,p):
    from psycopg.rows import dict_row
    with db.cursor(row_factory=dict_row) as cursor:
        cursor.execute(f'SELECT * FROM {SCHEMA}.rough_tasks WHERE id=%s FOR UPDATE',(p['task'],));t=cursor.fetchone()
    if not t or t['lease']!=p['lease'] or t['owner']!=p['owner']:raise ValueError('stale_attempt')
    if t['status']!='running' or t['deadline']<time.time():raise ValueError('attempt_not_live')
    fence(db,t);return t

def operation(root,profile,p):
    database,_=native();op=p['op']
    if op=='refresh':return refresh(root,profile)
    if op=='status':return status(profile)
    if op=='telemetry_report':
        owner=p['owner']
        if not re.fullmatch('[A-Za-z0-9_-]+',owner):raise ValueError('owner_name')
        folder=root/'worker_telemetry';folder.mkdir(exist_ok=True)
        path=folder/(owner+'.json');tmp=path.with_suffix('.partial');tmp.write_text(json.dumps(p['delivery']));tmp.replace(path)
        return {'recorded':True}
    if op=='owned':
        with database() as db:
            from psycopg.rows import dict_row
            with db.cursor(row_factory=dict_row) as c:
                c.execute(f"SELECT * FROM {SCHEMA}.rough_tasks WHERE profile=%s AND owner=%s AND status IN ('running','reconciliation_required') ORDER BY queued",(profile,p['owner']))
                return {'tasks':c.fetchall()}
    if op=='resume':
        if p.get('process_absent') is not True:raise ValueError('process_absence_required')
        with database() as db:
            row=db.execute(f'SELECT owner,lease,status FROM {SCHEMA}.rough_tasks WHERE id=%s FOR UPDATE',(p['task'],)).fetchone()
            if not row or row[0]!=p['owner'] or row[1]!=p['lease'] or row[2] not in ('running','reconciliation_required'):raise ValueError('resume_fence')
            db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='running',deadline=%s,updated=%s WHERE id=%s",(time.time()+300,time.time(),p['task']))
        return {'resumed':True}
    if op=='claim':
        if p['kind'] not in ('prepare','enrich','video'):raise ValueError('kind')
        with database() as db:
            from psycopg.rows import dict_row
            with db.cursor(row_factory=dict_row) as cursor:
                cursor.execute(f"SELECT * FROM {SCHEMA}.rough_tasks WHERE profile=%s AND kind=%s AND status='pending' ORDER BY queued,id FOR UPDATE SKIP LOCKED LIMIT 1",(profile,p['kind']));t=cursor.fetchone()
            if not t:return {'task':None}
            try:fence(db,t)
            except ValueError:
                db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='superseded',reason='current_source_fence',updated=%s WHERE id=%s",(time.time(),t['id']))
                db.execute(f"UPDATE {SCHEMA}.rough_campaign_sources SET status='superseded',reason='current_source_fence',updated=%s WHERE profile=%s AND asset=%s",(time.time(),profile,t['asset']))
                return {'task':None,'stale_task_disposed':True}
            lease=uuid.uuid4().hex;now=time.time()
            db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='running',attempt=attempt+1,owner=%s,lease=%s,deadline=%s,updated=%s WHERE id=%s",(p['owner'],lease,now+300,now,t['id']))
            db.execute(f'INSERT INTO {SCHEMA}.rough_attempts VALUES(%s,%s,%s,%s,%s,%s,NULL)',(lease,t['id'],p['owner'],now,now,'running'))
            db.execute(f"UPDATE {SCHEMA}.rough_campaign_sources SET status='running',updated=%s WHERE profile=%s AND asset=%s",(now,profile,t['asset']))
        return {'task':{**t,'owner':p['owner'],'lease':lease,'deadline':now+300,'status':'running'}}
    if op=='finish':
        with database() as db:
            replay=db.execute(f'''SELECT t.owner,t.lease,t.status,r.digest,r.host_root,r.evidence FROM {SCHEMA}.rough_tasks t
                LEFT JOIN {SCHEMA}.rough_outputs r ON r.digest=t.result_digest WHERE t.id=%s''',(p['task'],)).fetchone()
            if replay and replay[:3]==(p['owner'],p['lease'],'complete'):
                if json.loads((Path(replay[4])/'manifest.json').read_bytes())!=p['manifest']:raise ValueError('replay_manifest_changed')
                return {'digest':replay[3],'root':replay[4],'committed_readback':True,'replayed':True}
    with database() as db:
        t=locked(db,p)
        folder=root/'attempts'/t['id']/p['lease']
        if op=='renew':
            db.execute(f'UPDATE {SCHEMA}.rough_tasks SET deadline=%s,updated=%s WHERE id=%s',(time.time()+300,time.time(),t['id']))
            return {'renewed':True}
        if op=='input':
            path=Path(t['payload']['input']);raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=t['payload']['input_sha256']:raise ValueError('task_input_pin')
            return {'input':json.loads(raw),'input_sha256':t['payload']['input_sha256']}
        if op=='frames':
            spec=json.loads(Path(t['payload']['input']).read_bytes());items=spec.get('samples',[])
            if t['kind']!='prepare':items=[x['sample'] for x in spec['panels']]
            selected=p['indices']
            if len(selected)>8 or any(type(i)!=int or not 0<=i<len(items) for i in selected):raise ValueError('frame_batch')
            out=[]
            for i in selected:
                sample=items[i];path=Path(sample['retained_path']);raw=path.read_bytes()
                if hashlib.sha256(raw).hexdigest()!=sample['sha256']:raise ValueError('frame_custody')
                value={'index':i,'sha256':sample['sha256'],'content':base64.b64encode(raw).decode()}
                if t['kind']!='prepare':
                    from rollout_views import render
                    with span('views.render_source_bound'):
                        data,view=render(raw,spec['panels'][i],i)
                        seal(root/'views'/digest(spec)/view['image'],data)
                    value.update(view=view,view_content=base64.b64encode(data).decode())
                out.append(value)
            return {'frames':out}
        if op=='upload':
            name=p['name']
            if Path(name).name!=name:raise ValueError('basename')
            raw=base64.b64decode(p['content'],validate=True)
            if len(raw)>32*1024**2 or hashlib.sha256(raw).hexdigest()!=p['sha256']:raise ValueError('upload_digest_or_size')
            seal(folder/name,raw);return {'sha256':p['sha256']}
        if op=='fail':
            if p.get('process_reaped') is not True:raise ValueError('cleanup_proof_required')
            reason=str(p['reason'])[:200];retry=t['kind']=='prepare' and t['attempt']<3
            state='pending' if retry else 'failed'
            seal(folder/'failure.json',encoded(p))
            db.execute(f'UPDATE {SCHEMA}.rough_tasks SET status=%s,reason=%s,updated=%s WHERE id=%s',(state,reason,time.time(),t['id']))
            db.execute(f'UPDATE {SCHEMA}.rough_attempts SET status=%s,updated=%s,receipt=%s::jsonb WHERE lease=%s',('failed',time.time(),json.dumps(p),p['lease']))
            return {'status':state}
        if op!='finish':raise ValueError('unknown_operation')
        manifest=p['manifest']
        for name,sha in manifest.items():
            if Path(name).name!=name or hashlib.sha256((folder/name).read_bytes()).hexdigest()!=sha:raise ValueError('manifest_binding')
        seal(folder/'manifest.json',encoded(manifest))
        spec=json.loads(Path(t['payload']['input']).read_bytes());source=fence(db,t)
        config=json.loads((root/'config.json').read_bytes())
        _,snapshot=native();jobs,stages=snapshot();job=next(j for j in jobs if j['asset']==t['asset'])
        fresh=source_spec(job,stages.get((job['asset'],job['source_version']),[]),profile,db)
        if any(fresh[k]!=spec[k] for k in ('source_version','source_sha256','binding_digest')):raise ValueError('native_changed_before_commit')
        if t['kind']=='prepare':
            result=json.loads((folder/'prepared.json').read_bytes())
            if any(result[k]!=spec[k] for k in ('asset','source_version','source_sha256','binding_digest','profile')) or result['input_sha256']!=digest(spec):raise ValueError('preparation_lineage')
            if len(result['samples'])!=len(spec['samples']):raise ValueError('sample_inventory')
            if result['producer_sha256']!=config['files']['rollout_prepare.py']:raise ValueError('preparation_producer_pin')
            native_rows={r['id']:r for r in spec['observations']}
            if len(result['observations'])!=len(native_rows) or {r['native_observation_id'] for r in result['observations']}!=set(native_rows):raise ValueError('native_observation_coverage')
            for row in result['observations']:
                native_row=native_rows[row['native_observation_id']]
                if row['sample_id']!=native_row['sample_id'] or row['box']!=native_row['box']:raise ValueError('native_observation_binding')
                actual_index=next(i for i,s in enumerate(spec['samples']) if s['id']==native_row['sample_id'])
                if row['frame_index']!=actual_index or row['time']!=spec['samples'][actual_index]['time']:raise ValueError('observation_index_time_binding')
            for index,(a,b) in enumerate(zip(result['samples'],spec['samples'])):
                if type(a.get('frame_index')) is not int or a['frame_index']!=index:raise ValueError('prepared_sample_frame_index')
                if any(a[k]!=b[k] for k in ('id','sha256','pts','time_base','origin_pts','geometry','time')):raise ValueError('sample_binding')
            expected=clip_plan(result['samples'])
            if len(expected)!=len(result['clips']) or any(any(c[k]!=e[k] for k in e) for c,e in zip(result['clips'],expected)):raise ValueError('clip_membership')
            by_frame={s['frame_index']:s for s in result['samples']};obs=result['observations']
            for clip in result['clips']:
                indices=clip['witnesses'];panels=[{'frame_index':i,'sample':by_frame[i],'observations':[r for r in obs if r['frame_index']==i]} for i in indices]
                tracks=sorted({r['track'] for panel in panels for r in panel['observations']})
                # Each actor appears exactly once in one batch; all people remain context.
                batches=[tracks[i:i+6] for i in range(0,len(tracks),6)] or [[]]
                for n,actors in enumerate(batches):
                    scope=clip['scope']+f'-actors{n:03d}'
                    inp={**{k:spec[k] for k in ('asset','source_version','source_sha256','binding_digest','profile')},
                        'scope':scope,'start':clip['start'],'end':clip['end'],'tracks':actors,'panels':panels,'coverage':spec['coverage'],
                        'clip':clip,'prepared_sha256':manifest['prepared.json'],'trace_context':result.get('trace_context',{})}
                    path=root/'inputs'/(digest(inp)+'.json');seal(path,encoded(inp))
                    task(db,profile,t['asset'],'enrich',scope,{'input':str(path),'input_sha256':digest(inp),'trace_context':result.get('trace_context',{})})
            evidence={'preparation':manifest['prepared.json'],'clips':len(result['clips']),'samples':len(result['samples']),'pose_counts':result['counts'],'trace_id':result['trace_id']}
        else:
            answer=json.loads((folder/'answer.json').read_bytes());evidence=project(answer,spec)
            receipt=json.loads((folder/'result.json').read_bytes());request=json.loads((folder/'request.json').read_bytes())
            if receipt['exit']!=0 or receipt['answer_sha256']!=manifest['answer.json'] or receipt['request_sha256']!=manifest['request.json']:raise ValueError('provider_lineage')
            if request['input_sha256']!=digest(spec):raise ValueError('provider_input_lineage')
            if spec['tracks']:
                if request.get('producer_sha256')!=config['files']['rollout_infer.py']:raise ValueError('provider_producer_pin')
                for file,key in [('prompt.txt','prompt_sha256'),('schema.json','schema_sha256'),('views.json','views_sha256')]:
                    if request[key]!=manifest[file]:raise ValueError('provider_request_file_binding')
                if json.loads((folder/'schema.json').read_bytes())!=schema(spec['tracks']):raise ValueError('schema_contract')
                context={k:v for k,v in spec.items() if k not in ('panels','trace_context')}
                context['observations_by_frame']=[{'frame_index':q['frame_index'],'time':q['sample']['time'],'tracks':[r['track'] for r in q['observations']]} for q in spec['panels']]
                if (folder/'prompt.txt').read_text()!=PROMPT+'\nExact scope metadata: '+json.dumps(context,sort_keys=True):raise ValueError('prompt_contract')
                views=json.loads((folder/'views.json').read_bytes())
                if len(views)!=len(spec['panels']):raise ValueError('view_count')
                for view,panel in zip(views,spec['panels']):
                    if view['frame_index']!=panel['frame_index'] or view['source_sample_sha256']!=panel['sample']['sha256'] or manifest.get(view['image'])!=view['sha256']:raise ValueError('view_binding')
                    from rollout_views import render
                    index=spec['panels'].index(panel)
                    with span('publication.reconstruct_view'):
                        actual,expected=render(Path(panel['sample']['retained_path']).read_bytes(),panel,index)
                    if view!=expected or hashlib.sha256(actual).hexdigest()!=manifest[view['image']]:raise ValueError('view_pixels_or_geometry_changed')
            evidence.update(model_requested=request['model_requested'],model_resolved=None,usage=receipt.get('usage'),trace_id=receipt.get('trace_id'),
                request_sha256=manifest['request.json'],answer_sha256=manifest['answer.json'])
        evidence['host_validator_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        seal(folder/'validated.json',encoded(evidence));out_digest=digest(evidence)
        db.execute(f'''INSERT INTO {SCHEMA}.rough_outputs VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s) ON CONFLICT(digest) DO NOTHING''',
            (out_digest,t['id'],profile,t['asset'],t['scope'],source[0],source[1],source[2],json.dumps(evidence),str(folder),time.time()))
        db.execute(f"UPDATE {SCHEMA}.rough_tasks SET status='complete',result_digest=%s,updated=%s WHERE id=%s",(out_digest,time.time(),t['id']))
        db.execute(f"UPDATE {SCHEMA}.rough_attempts SET status='complete',updated=%s,receipt=%s::jsonb WHERE lease=%s",(time.time(),json.dumps({'digest':out_digest,'root':str(folder)}),p['lease']))
    # ACK only after commit and a new connection's readback.
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        actual=db.execute(f'SELECT evidence FROM {SCHEMA}.rough_outputs WHERE digest=%s',(out_digest,)).fetchone()
        if not actual or actual[0]!=evidence:raise ValueError('committed_readback')
    return {'digest':out_digest,'root':str(folder),'committed_readback':True}

def main():
    global CLOCK
    root=Path(sys.argv[1]);config=json.loads((root/'config.json').read_bytes())
    if len(sys.argv)>2 and sys.argv[2]=='--daemon':
        import fcntl
        import threading
        from rollout_telemetry import Telemetry
        CLOCK=Telemetry(root/'telemetry/daemon','piglet-coordinator-daemon','piglet/cpu')
        lock=(root/'coordinator.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def intake():
            while True:
                try:refresh(root,config['profile'])
                except Exception as exc:seal(root/'errors'/('intake-'+str(time.time_ns())+'.json'),encoded({'error':type(exc).__name__,'reason':str(exc)[:200],'observed':time.time()}))
                time.sleep(300)
        threading.Thread(target=intake,daemon=True).start()
        while True:
            try:
                with span('coordinator.video_join_scan'):
                    joins(root,config['profile'])
                write_metrics(root,config['profile'])
            except Exception as exc:
                seal(root/'errors'/(str(time.time_ns())+'.json'),encoded({'error':type(exc).__name__,'reason':str(exc)[:200],'observed':time.time()}))
            finally:
                try:
                    from rollout_telemetry import drain
                    drain(root/'telemetry')
                except Exception as exc:
                    seal(root/'errors'/('telemetry-'+str(time.time_ns())+'.json'),encoded({'error':type(exc).__name__,'reason':str(exc)[:200],'observed':time.time()}))
            time.sleep(15)
    else:
        from rollout_telemetry import Telemetry
        p=json.load(sys.stdin);CLOCK=Telemetry(root/'telemetry','piglet-coordinator','piglet/cpu')
        try:
            with CLOCK.span('coordinator.'+p['op'],carrier=p.get('trace_context')):
                result=operation(root,config['profile'],p)
            print(json.dumps(result))
        finally:CLOCK.flush()

if __name__=='__main__':main()
