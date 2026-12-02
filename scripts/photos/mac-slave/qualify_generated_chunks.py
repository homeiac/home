#!/usr/bin/env python3
"""Generated-only independent chunk qualification; never accepts household input.

Actual execution is reserved to the fleet owner under its admitted CPU envelope.
All media, disposable queue, claims and process groups belong to a NEW root.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from fractions import Fraction
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import runpy
import signal
import sqlite3
import subprocess
import sys
import time
import threading
from types import SimpleNamespace
import uuid

CORE_SHA='f0f73c7b1e489779f7ae9587960ac19da4da94020b5e11ce05b50c1ec9a02f8d'
SEAL_SHA='f74c7c75098fe18d9ed8c9a3183647a0841ce19ec0db28a5a4809aed027e7f84'
MEDIA_STAGES=('decode','person','pose')
LOG_BOUND=16*1024*1024
CANCEL=threading.Event()


def write(path,value):
    path.write_text(json.dumps(value,sort_keys=True,allow_nan=False)+'\n')


def file_hash(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def stamp(path):
    if path.resolve()!=path or path.is_symlink() or not path.is_file():raise ValueError('canonical_regular_fixture')
    s=path.stat();return tuple(getattr(s,k) for k in ('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns'))


def alive_group(pgid):
    try:os.killpg(pgid,0);return True
    except ProcessLookupError:return False
    except PermissionError:return None


def group_drain(child,until):
    """Only this harness-created session; never signal a supplied PID/group."""
    while True:
        child.poll()
        state=alive_group(child.pid)
        if state is None:return False
        if state is False:return True
        if time.monotonic()>=until:return False
        time.sleep(.02)



def process(argv,*,folder,deadline,env):
    """Native child and descendants must be positively absent, even on success."""
    if CANCEL.is_set():raise InterruptedError('fixture_cancelled')
    if not math.isfinite(deadline) or time.time()>=deadline:raise TimeoutError('fixture_deadline_before_spawn')
    folder.mkdir(parents=True,exist_ok=False)
    start=time.time_ns();mono=time.monotonic();child=None;error=None;clean=False;forced=False
    with (folder/'stdout').open('wb') as stdout,(folder/'stderr').open('wb') as stderr:
        try:
            child=subprocess.Popen(argv,stdout=stdout,stderr=stderr,env=env,start_new_session=True)
            native={'pid':child.pid,'pgid':child.pid,'spawned_ns':time.time_ns(),'parent_pid':os.getpid()}
            proc=Path('/proc')/str(child.pid)/'stat'
            if proc.exists():
                try:
                    native['start_ticks']=int(proc.read_text().rsplit(')',1)[1].split()[19])
                    native['boot_id']=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
                except (OSError,ValueError,IndexError):native['start_identity']='unavailable'
            write(folder/'started.json',{'argv':argv,'native':native})
            while child.poll() is None:
                if CANCEL.is_set():raise InterruptedError('fixture_cancelled')
                if time.time()>=deadline:raise TimeoutError('fixture_process_deadline')
                if any(os.fstat(f.fileno()).st_size>LOG_BOUND for f in (stdout,stderr)):raise ValueError('fixture_log_bound')
                time.sleep(.03)
            if any(os.fstat(f.fileno()).st_size>LOG_BOUND for f in (stdout,stderr)):raise ValueError('fixture_log_bound')
            clean=group_drain(child,time.monotonic()+.3)
            if not clean:raise RuntimeError('fixture_descendants_remain')
            if child.returncode:raise RuntimeError('fixture_child_exit_'+str(child.returncode))
        except BaseException as exc:error=exc
        finally:
            if child is not None:
                if child.poll() is None:
                    forced=True
                    try:os.killpg(child.pid,signal.SIGTERM)
                    except (ProcessLookupError,PermissionError):pass
                    try:child.wait(timeout=5)
                    except subprocess.TimeoutExpired:pass
                    clean=group_drain(child,time.monotonic()+5)
                    if not clean and child.poll() is None:
                        try:os.killpg(child.pid,signal.SIGKILL)
                        except (ProcessLookupError,PermissionError):pass
                        try:child.wait(timeout=5)
                        except subprocess.TimeoutExpired:pass
                        clean=group_drain(child,time.monotonic()+5)
                # Once the leader is reaped, never signal a possibly reused
                # numeric group. Remaining descendants make cleanup unknown;
                # the enclosing owner unit retains cleanup responsibility.
                child.poll()
                receipt={'argv':argv,'pid':child.pid,'pgid':child.pid,'started_ns':start,'ended_ns':time.time_ns(),
                         'native_identity':native,'wall_seconds':time.monotonic()-mono,'exit':child.returncode,'all_reaped':clean,
                         'remaining_pids':[] if clean else None,'forced_cleanup':forced,
                         'error':None if error is None else type(error).__name__+':'+str(error)}
                write(folder/'receipt.json',receipt)
            else:receipt={'all_reaped':False,'error':'spawn_failed'};write(folder/'receipt.json',receipt)
    if error is not None:raise error
    if not clean:raise RuntimeError('fixture_cleanup_unknown')
    return receipt


def telemetry(path):
    if not path.is_file():raise ValueError('actual_otel_journal_required')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        rows=db.execute('SELECT stage,count(*),sum(end_ns-start_ns),min(start_ns),max(end_ns) FROM spans GROUP BY stage').fetchall()
    if not rows:raise ValueError('empty_otel_journal')
    return {stage:{'spans':count,'seconds':duration/1e9,'first_ns':first,'last_ns':last} for stage,count,duration,first,last in rows}


def replay_delta(before,after):
    delta={k:after.get(k,{}).get('spans',0)-before.get(k,{}).get('spans',0) for k in MEDIA_STAGES}
    if any(delta.values()):raise ValueError('replay_repeated_decode_or_model_work')
    return delta


def load_runtime(args):
    roots=[args.module_root,args.perf_root,*args.site_path]
    for p in roots:
        if not p.is_absolute() or p.resolve()!=p or not p.is_dir():raise ValueError('runtime_path')
    for relative,expected in [('cricket/independent_chunks.py',CORE_SHA),('photo_geometry/resident_source.py',SEAL_SHA)]:
        if file_hash(args.module_root/relative)!=expected:raise ValueError('required_runtime_pin')
    sys.path[:0]=[str(p) for p in roots]
    c=importlib.import_module('cricket.independent_chunks');rs=importlib.import_module('photo_geometry.resident_source')
    if Path(c.__file__).resolve()!=args.module_root/'cricket/independent_chunks.py' or Path(rs.__file__).resolve()!=args.module_root/'photo_geometry/resident_source.py':raise ValueError('runtime_import_origin')
    from cricket.temporal_queue import Queue
    from cricket.whole_video import stream_clock,intervals
    from cricket import remote_video
    start=runpy.run_path(str(args.perf_root/'workload.py'))['start']
    return SimpleNamespace(c=c,seal=rs.seal,Queue=Queue,stream_clock=stream_clock,intervals=intervals,
                           verify_models=remote_video.verify_models,start=start,join=c.join_completed)


def child_command(args,request,pin,source,output,returned,session):
    argv=[str(args.python),'-m','cricket.independent_chunks','--request',str(request),'--request-sha256',pin,
          '--source',str(source),'--output',str(output),'--return',str(returned),'--session',str(session),
          '--progress',str(returned.with_suffix('.progress.json'))]
    for k in ('person_models','pose_models','ffmpeg','ffprobe'):argv+=['--'+k.replace('_','-'),str(getattr(args,k))]
    return argv


def run(args,*,loader=load_runtime,supervisor=process):
    """Construct two independent attempts under a disposable generated parent."""
    started=time.time_ns();setup=time.monotonic();root=args.root
    if not root.is_absolute() or root.resolve()!=root or root.exists():raise ValueError('new_canonical_fixture_root_required')
    if not math.isfinite(args.deadline) or time.time()>=args.deadline:raise TimeoutError('fixture_deadline')
    if type(args.workers) is not int or not 1<=args.workers<=2:raise ValueError('fixture_two_intervals_admitted_workers')
    if args.python.resolve()!=Path(sys.executable).resolve():raise ValueError('harness_and_worker_python_must_match')
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    write(root/'scope.json',{'generated_only':True,'household_jobs':0,'model_calls_before_owner_execution':0,'started_ns':started})
    api=loader(args);c=api.c
    params={k:getattr(args,k) for k in ('person_models','pose_models','ffmpeg','ffprobe')}
    api.verify_models(params,args.model_pins)
    env={**os.environ,'PYTHONPATH':os.pathsep.join(str(p) for p in [args.module_root,args.perf_root,*args.site_path]),'PYTHONDONTWRITEBYTECODE':'1'}
    receipts=[]
    def execute(argv,label):
        result=supervisor(argv,folder=root/'processes'/label,deadline=args.deadline,env=env)
        if result.get('all_reaped') is not True or result.get('remaining_pids')!=[] or result.get('exit')!=0:raise ValueError('positive_fixture_cleanup_required')
        receipts.append(result);return result
    def check():
        if CANCEL.is_set():raise InterruptedError('fixture_cancelled')
        if time.time()>=args.deadline:raise TimeoutError('fixture_deadline')
        if source.exists() and source_version is not None and stamp(source)!=source_version:raise ValueError('fixture_source_version_changed')
    source=root/'fixture.mov';source_version=None
    execute([str(args.ffmpeg),'-v','error','-f','lavfi','-i','testsrc2=size=64x64:rate=8','-t','16',
             '-c:v','mpeg4','-threads','1','-output_ts_offset','2',str(source)],'generate')
    source_version=stamp(source)
    execute([str(args.ffprobe),'-v','error','-select_streams','v:0','-show_frames','-show_entries','frame=pts','-of','json',str(source)],'probe')
    expected=[int(x['pts']) for x in json.loads((root/'processes/probe/stdout').read_bytes())['frames']]
    if not expected or expected[0]<=0 or expected!=sorted(set(expected)):raise ValueError('generated_nonzero_monotonic_pts_required')
    origin,tb,duration=api.stream_clock(source,args.ffprobe);windows=list(api.intervals(duration))
    if len(windows)!=2 or origin!=expected[0]:raise ValueError('fixture_default_two_interval_clock')
    profile_argv=[str(args.python),'-m','cricket.independent_chunks','--qualify-profile']
    for k,v in params.items():profile_argv+=['--'+k.replace('_','-'),str(v)]
    execute(profile_argv,'profile');profile=json.loads((root/'processes/profile/stdout').read_bytes())
    # Generated file has no externally supplied digest. Report this provenance
    # pass separately from the ONE seal pass; never claim one total media read.
    hashing=time.monotonic();source_sha=file_hash(source);digest_seconds=time.monotonic()-hashing;check()
    asset='generated-chunk-fixture-'+uuid.uuid4().hex;version='generated-v1'
    sealed=api.seal(source,root=root,backend=args.backend,source_identity={'asset':asset,'source_version':version},
                    source_sha256=source_sha,source_bytes=source_version[2],current_authority=lambda packet:(check() is None),proof_path=root/'source-seal.json')
    topology=root/'topology.json';write(topology,{args.backend:{'workloads':['cricket-indexer'],'uses':[]}});session=root/'session.json'
    api.start(SimpleNamespace(topology=topology,workload='cricket-indexer',run_id=asset,output_kind='media',
        stage=['source-read','decode','person','pose','associate','nominate','write','reuse','readback'],resource=[args.backend],live=False,session=session))
    dbpath=root/'generated-only.sqlite3'
    with sqlite3.connect(dbpath) as db:
        db.execute('CREATE TABLE jobs(asset TEXT PRIMARY KEY,source_version TEXT,state TEXT,duration_ms INTEGER,bytes INTEGER,evidence_manifest TEXT,access_observed REAL)')
        db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?)',(asset,version,'pending',int(duration*1000),source_version[2],None,None))
    q=api.Queue(dbpath);q.install();parent=q.claim(time.time(),args.deadline,limit=1,max_duration_ms=int(duration*1000)+1,max_bytes=source_version[2],assets=[asset])[0]
    chunks=c.ChunkQueue(q);chunks.install();current=lambda requested:version if requested==asset and check() is None else None
    plan=c.make_plan(asset,version,source_sha,source_version[2],origin,str(tb),str(duration),windows,{k:profile[k] for k in c.SEMANTIC_KEYS})
    chunks.register(parent,plan,current)
    cache={'backend':args.backend,'path':str(source),'root':str(root),'source_sha256':source_sha,'source_bytes':source_version[2],
           'seal':sealed['proof'],'seal_sha256':sealed['proof_sha256']}
    prepared=[]
    for i in range(2):
        request=chunks.issue(parent,plan,i,args.backend,profile,file_hash(session),cache,args.deadline,current)
        if request is None:raise ValueError('generated_chunk_issue')
        job=root/f'chunk-{i}';job.mkdir();rp=job/'request.json';rp.write_bytes(c.encoded(request));pin=c.sha(rp.read_bytes())
        control=job/'control';control.mkdir()
        (control/'session.json').write_bytes(session.read_bytes())
        if file_hash(control/'session.json')!=request['session_sha256']:raise ValueError('per_chunk_session_binding')
        prepared.append((request,job,rp,pin))
    setup_seconds=time.monotonic()-setup
    def execute_child(item,replay=False):
        request,job,rp,pin=item;label=f"chunk-{request['index']}-"+('replay' if replay else 'first')
        return execute(child_command(args,rp,pin,source,job/'output',job/'return.json',job/'control/session.json'),label)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:first=list(pool.map(execute_child,prepared))
    before={};returns={};observed=[]
    for request,job,rp,pin in prepared:
        check();returned=json.loads((job/'return.json').read_bytes());payloads=c.validate_return(request,returned,job/'output')
        observed.extend(x['pts'] for x in payloads['frames']['samples']);returns[pin]=returned
        before[pin]=telemetry(job/'control/telemetry.sqlite3')
        if any(before[pin].get(stage,{}).get('spans',0)<=0 for stage in ('decode','person')):raise ValueError('cold_decode_person_spans_required')
        if source_sha in returned['files'].values():raise ValueError('per_chunk_original_copy_detected')
    if observed!=expected:raise ValueError('original_pts_exact_correspondence')
    with ThreadPoolExecutor(max_workers=args.workers) as pool:replays=list(pool.map(lambda item:execute_child(item,True),prepared))
    after={};delta={};acceptance=[]
    for request,job,rp,pin in prepared:
        check();returned=json.loads((job/'return.json').read_bytes());c.validate_return(request,returned,job/'output')
        after[pin]=telemetry(job/'control/telemetry.sqlite3');delta[pin]=replay_delta(before[pin],after[pin])
        if returned!=returns[pin]:raise ValueError('replay_return_inventory_changed')
        cleanup={'request_sha256':pin,'return_sha256':c.sha(c.encoded(returned)),'all_reaped':True,'remaining_pids':[]}
        accepted=chunks.accept(parent,request,returned,job/'output',cleanup,current)
        duplicate=chunks.accept(parent,request,returned,job/'output',cleanup,current)
        if not accepted['new_chunk'] or duplicate['new_chunk'] or accepted['whole_source_credit']!=0:raise ValueError('generated_acceptance_replay')
        acceptance.append(accepted)
    records=chunks.completed(parent,plan,current);joined=api.join(parent,plan,records,root/'joined',current,check)
    again=api.join(parent,plan,records,root/'joined',current,check)
    if joined!=again:raise ValueError('join_replay_changed')
    join_delta={pin:replay_delta(after[pin],telemetry(job/'control/telemetry.sqlite3')) for request,job,rp,pin in prepared}
    frames=json.loads(Path(joined['frames']['manifest']).read_bytes())['payload']['samples']
    if [x['pts'] for x in frames]!=expected:raise ValueError('join_original_pts_correspondence')
    check()
    result={'schema':'generated-independent-chunk-qualification-v1','generated_only':True,'household_jobs':0,'whole_source_credit':0,
            'backend':args.backend,'execution_profile':profile,'core_sha256':CORE_SHA,'resident_source_sha256':SEAL_SHA,
            'source_version_unchanged':True,'source_sha256':source_sha,'source_bytes':source_version[2],'samples':len(expected),
            'origin_pts':origin,'intervals':plan['intervals'],'chunks':2,'one_seal':sealed['accounting'],
            'generated_digest_input_bytes':source_version[2],'generated_digest_seconds':digest_seconds,
            'per_chunk_original_copies':0,'original_pts_correspondence':True,'replay_stage_deltas':delta,
            'telemetry_first_per_chunk':before,'telemetry_scope':'independent external per-chunk journals, identical request-bound session bytes',
            'join_stage_deltas':join_delta,'setup_seconds':setup_seconds,'worker_first':first,'worker_replay':replays,
            'started_ns':started,'ended_ns':time.time_ns(),'wall_seconds':(time.time_ns()-started)/1e9,
            'all_owned_children_reaped':all(x['all_reaped'] for x in receipts),'join_replay_identical':True,
            'canonical_published':False,'capacity_qualification':False}
    write(root/'qualification.json',result);return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','python','module-root','perf-root','model-pins','person-models','pose-models','ffmpeg','ffprobe'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--site-path',type=Path,action='append',default=[]);p.add_argument('--deadline',type=float,required=True)
    p.add_argument('--backend',required=True);p.add_argument('--workers',type=int,required=True)
    a=p.parse_args()
    def stop(signum,frame):CANCEL.set()
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    run(a);print(str(a.root/'qualification.json'))

if __name__=='__main__':main()
