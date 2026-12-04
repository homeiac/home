"""Optional Mac Daft worker: Piglet owns tasks, leases, retries and result ACKs."""
import argparse
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import threading
import time
import daft
from rollout_io import pin,seal
from rollout_contract import encoded
from rollout_telemetry import Telemetry

def bridge(config,**packet):
    from opentelemetry import propagate
    carrier={};propagate.inject(carrier);packet['trace_context']=carrier
    command=config['ssh_command']+[shlex.join([config['server_python'],config['server_script'],config['server_root']])]
    r=subprocess.run(command,input=json.dumps(packet),capture_output=True,text=True,timeout=45)
    if r.returncode:raise RuntimeError('server_operation_failed:'+packet['op']+':'+r.stderr[-300:])
    return json.loads(r.stdout)

def publication_manifest(root,kind):
    """Seal the exact completed attempt before any remote publication."""
    names=['prepared.json'] if kind=='prepare' else ['answer.json','request.json','result.json','projection.json','views.json','prompt.txt','schema.json']
    names += [p.name for p in sorted(root.glob('view-*.png'))]
    names += [n for n in ('events.jsonl','stderr.txt','exit.json','process.json') if (root/n).exists()]
    manifest={name:pin(root/name) for name in names}
    seal(root/'publication-manifest.json',encoded(manifest))
    return manifest

def publish(config,key,root,manifest):
    """Upload immutable bytes and recover an already committed exact attempt."""
    for name,sha in manifest.items():
        raw=(root/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError('retained_publication_changed')
    try:
        result=bridge(config,op='finish',manifest=manifest,**key)
    except RuntimeError:
        for name,sha in manifest.items():
            bridge(config,op='upload',name=name,sha256=sha,content=base64.b64encode((root/name).read_bytes()).decode(),**key)
        result=bridge(config,op='finish',manifest=manifest,**key)
    seal(root/'server-receipt.json',encoded(result));return result

def process_absent(folder):
    """Check the launched session/group, not just its already-reaped parent PID."""
    import psutil
    path=folder/'process.json'
    prior=json.loads(path.read_bytes()) if path.exists() else {}
    pgid=prior.get('pgid',prior.get('pid'));sid=prior.get('sid',prior.get('pid'))
    for p in psutil.process_iter(['pid','cmdline']):
        try:
            if pgid is not None and os.getpgid(p.pid)==pgid:return False
            if sid is not None and os.getsid(p.pid)==sid:return False
            if str(folder.resolve()) in (p.info['cmdline'] or []):return False
        except (ProcessLookupError,psutil.NoSuchProcess):continue
        except (PermissionError,psutil.AccessDenied):
            if p.pid==prior.get('pid'):return False
    return True

def reconcile(config,root,owner):
    """Hold an ambiguous attempt individually; never block unrelated claims."""
    tasks={t['lease']:t for t in bridge(config,op='owned',owner=owner)['tasks']}
    for path in root.glob('tasks/*/*/publication-manifest.json'):
        if not (path.parent/'server-receipt.json').exists():
            old=json.loads((path.parent/'task.json').read_bytes());tasks.setdefault(old['lease'],old)
    for old in tasks.values():
        folder=root/'tasks'/old['id']/old['lease'];key={'task':old['id'],'lease':old['lease'],'owner':owner}
        try:
            if not process_absent(folder):raise RuntimeError('prior_process_group_or_session_live')
            manifest_path=folder/'publication-manifest.json'
            if manifest_path.exists():
                # Exact committed replay works without resuming an already complete lease.
                manifest=json.loads(manifest_path.read_bytes())
                try:
                    result=bridge(config,op='finish',manifest=manifest,**key)
                    seal(folder/'server-receipt.json',encoded(result));continue
                except RuntimeError:pass
            complete=(folder/'prepared.json').exists() if old['kind']=='prepare' else (folder/'result.json').exists() and (folder/'projection.json').exists()
            if not complete and old['kind']!='prepare':raise RuntimeError('partial_provider_bundle_retained_no_resubmission')
            bridge(config,op='resume',**key,process_absent=True)
            if complete:publish(config,key,folder,publication_manifest(folder,old['kind']))
            else:bridge(config,op='fail',**key,process_reaped=True,reason='worker_restart_incomplete_preparation_process_group_absent')
        except Exception as exc:
            seal(folder/'recovery'/f'{time.time_ns()}.json',encoded({'error':type(exc).__name__,'reason':str(exc),'observed':time.time(),'held_without_model_resubmission':True}))

def work(config,t,worker_root):
    key={'task':t['id'],'lease':t['lease'],'owner':t['owner']};root=worker_root/'tasks'/t['id']/t['lease'];root.mkdir(parents=True,exist_ok=True)
    seal(root/'task.json',encoded(t));stop=threading.Event();lost=threading.Event()
    def heartbeat():
        while not stop.wait(45):
            try:bridge(config,op='renew',**key)
            except Exception:lost.set();return
    keeper=threading.Thread(target=heartbeat,daemon=True);keeper.start()
    telemetry=Telemetry(root/'worker-telemetry',t['owner'],'mac/mps' if t['kind']=='prepare' else 'chatgpt/luna')
    process=None
    try:
        with telemetry.span('worker.task',carrier=t['payload'].get('trace_context'),task=t['id'],attempt=t['attempt']+1) as parent:
            with telemetry.span('source.fetch_bound_input'):
                inp=bridge(config,op='input',**key)['input'];seal(root/'input.json',encoded(inp))
            items=inp['samples'] if t['kind']=='prepare' else inp['panels']
            views=[]
            with telemetry.span('source.transfer_frames',frames=len(items)):
                for offset in range(0,len(items),8):
                    response=bridge(config,op='frames',indices=list(range(offset,min(offset+8,len(items)))),**key)
                    for item in response['frames']:
                        raw=base64.b64decode(item['content'],validate=True)
                        if hashlib.sha256(raw).hexdigest()!=item['sha256']:raise ValueError('frame_transfer_sha')
                        name=inp['samples'][item['index']]['file'] if t['kind']=='prepare' else f'frame-{item["index"]:04d}.jpg'
                        seal(root/name,raw)
                        if 'view' in item:
                            view=item['view'];data=base64.b64decode(item['view_content'],validate=True)
                            if hashlib.sha256(data).hexdigest()!=view['sha256']:raise ValueError('canonical_view_transfer')
                            seal(root/view['image'],data);views.append(view)
            if t['kind']!='prepare':seal(root/'views.json',encoded(views))
            stage='rollout_prepare.py' if t['kind']=='prepare' else 'rollout_infer.py'
            command=[sys.executable,str(Path(__file__).with_name(stage)),str(root),config['mps_runtime'] if t['kind']=='prepare' else t['owner']]
            env={**os.environ,'PYTORCH_ENABLE_MPS_FALLBACK':'0','OMP_NUM_THREADS':'2','YOLO_CONFIG_DIR':str(worker_root/'ultralytics-config'),
                'MPLCONFIGDIR':str(worker_root/'matplotlib-config'),'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1',
                'ROUGH_TRACE_CONTEXT':json.dumps(telemetry.carrier())}
            with telemetry.span('worker.execute_stage',stage=stage):
                env['ROUGH_TRACE_CONTEXT']=json.dumps(telemetry.carrier())
                with (root/'worker.log').open('a') as log:
                    process=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                    import psutil
                    seal(root/'process.json',encoded({'pid':process.pid,'pgid':os.getpgid(process.pid),'sid':os.getsid(process.pid),
                        'create_time':psutil.Process(process.pid).create_time(),'started':time.time(),'command':command}))
                    exit_code=process.wait()
                seal(root/'exit.json',encoded({'exit':exit_code,'reaped':True,'observed':time.time()}))
                if exit_code:raise RuntimeError('stage_exit_'+str(exit_code))
            if lost.is_set():raise RuntimeError('lease_authority_lost_result_retained')
            manifest=publication_manifest(root,t['kind'])
            with telemetry.span('publication.transfer_validate_commit_readback'):
                result=publish(config,key,root,manifest)
        return {'task':t['id'],'status':'complete','receipt':result}
    except Exception as exc:
        failure={'error':type(exc).__name__,'reason':str(exc),'observed':time.time()}
        seal(root/'failure.json',encoded(failure))
        completed=(root/'prepared.json').exists() if t['kind']=='prepare' else (root/'projection.json').exists()
        if not completed and (process is None or process.poll() is not None) and process_absent(root):
            try:bridge(config,op='fail',reason=failure['reason'],process_reaped=True,**key)
            except Exception:pass
        return {'task':t['id'],'status':'failed','error':type(exc).__name__,'reason':str(exc)}
    finally:
        stop.set();keeper.join(timeout=2);telemetry.flush()

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--kind',choices=['prepare','enrich','video'],required=True)
    p.add_argument('--owner',required=True);p.add_argument('--once',action='store_true');a=p.parse_args();config=json.loads(a.config.read_bytes())
    root=Path(config['worker_root'])/a.owner;root.mkdir(parents=True,exist_ok=True)
    lock=(root/'worker.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for name,sha in config['code_files'].items():
        if pin(Path(__file__).with_name(name))!=sha:raise ValueError('frozen_worker_code_changed')
    def export_retained():
        from rollout_telemetry import drain
        while True:
            try:bridge(config,op='telemetry_report',owner=a.owner,delivery=drain(root))
            except Exception:pass
            time.sleep(30)
    threading.Thread(target=export_retained,daemon=True).start()
    reconcile(config,root,a.owner);last_reconcile=time.monotonic()
    # A Daft UDF owns actual stage execution; its serializable payload is only the task/config.
    @daft.func(return_dtype=daft.DataType.string())
    def execute(packet:str)->str:
        return json.dumps(work(config,json.loads(packet),root))
    while True:
        if time.monotonic()-last_reconcile>60:
            reconcile(config,root,a.owner);last_reconcile=time.monotonic()
        t=bridge(config,op='claim',kind=a.kind,owner=a.owner)['task']
        if t:
            frame=daft.from_pylist([{'task':json.dumps(t)}]);out=frame.select(execute(frame['task']).alias('result')).to_arrow().to_pylist()[0]['result'];print(out,flush=True)
        if a.once:break
        if not t:time.sleep(10)

if __name__=='__main__':main()
