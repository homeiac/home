"""Server-pod Daft driver for missing GPU-decoded indexing frames."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import time
import re
from urllib.parse import quote

import daft
import paramiko
import ray

from gpu_video import GpuVideoFrames
from pg_results import native_frames, prepare, publish
from progress_metrics import export_progress


def main():
    pins={name:hashlib.sha256(Path('/bundle',name).read_bytes()).hexdigest()
          for name in ('gpu_video.py','display_geometry.py','video_inputs.py','video_job.py','pg_results.py','progress_metrics.py')}
    profile=hashlib.sha256(json.dumps({'code':pins,'av':'17.0.1','daft':daft.__version__,'hz':8},sort_keys=True).encode()).hexdigest()
    ray.init(address=os.environ['RAY_ADDRESS'],runtime_env={
        'working_dir':'/bundle',
        'env_vars':{k:v for k,v in os.environ.items() if (k.startswith('OTEL_') and k!='OTEL_RESOURCE_ATTRIBUTES') or k=='DO_NOT_TRACK'}})
    daft.set_runner_ray();decoder=GpuVideoFrames()
    while True:
        # Fail the driver when its Ray epoch disappears. Kubernetes recreates
        # the client/runner; retaining a dead actor handle cannot make progress.
        ray.nodes()
        client=paramiko.SSHClient();client.load_host_keys('/hostkeys/known_hosts')
        client.connect('pumped-piglet.maas',username='root',key_filename='/credentials/id_ed25519',
                       allow_agent=False,look_for_keys=False,timeout=20,banner_timeout=20,auth_timeout=20)
        with client,client.open_sftp() as sftp:
            prepare()
            code=Path('/bundle/video_inputs.py').read_bytes()
            remote='/var/lib/household-video-daft/video-inputs-'+pins['video_inputs.py']+'.py'
            try:
                with sftp.open(remote,'rb') as stream:
                    if stream.read()!=code:raise ValueError('immutable_input_code_changed')
            except FileNotFoundError:
                with sftp.open(remote+'.partial','wb') as stream:stream.write(code)
                sftp.posix_rename(remote+'.partial',remote)
            def call(packet):
                stdin,stdout,stderr=client.exec_command(shlex.join(['/usr/bin/python3',remote]))
                stdin.write(json.dumps(packet)+'\n');stdin.flush();stdin.channel.shutdown_write()
                raw=stdout.read();error=stderr.read()
                if stdout.channel.recv_exit_status():raise RuntimeError(error.decode(errors='replace')[-2000:])
                return json.loads(raw)
            def mkdirs(path):
                parent=str(Path(path).parent)
                try:sftp.stat(path)
                except FileNotFoundError:
                    if parent!='/':mkdirs(parent)
                    sftp.mkdir(path,mode=0o700)
            packet=call({'profile':profile,'reuse_code_sha256':{k:pins[k] for k in ('gpu_video.py','display_geometry.py')},
                         'gpu_image':os.environ['DAFT_GPU_IMAGE']})
            completed=reused=0;failures=[]
            for spec in packet['videos']:
                if spec.get('reused'):
                    with sftp.open(spec['receipt'],'rb') as stream:result=json.load(stream)
                    retained=call({'action':'commit','receipt':result,'directory':str(Path(spec['receipt']).parent),'gpu_image':os.environ['DAFT_GPU_IMAGE']})
                    result=retained.pop('accepted_receipt')
                    publication=publish(result,retained)
                    reused+=1
                    print(json.dumps({'state':'gpu_frames_reused','asset':spec['asset'],**publication}),flush=True)
                    continue
                directory='/var/lib/household-video-daft/keyframe-evidence/'+spec['asset']+'/'+spec['source_sha256']+'/'+profile
                stage='native_pg_read'
                try:
                    accepted=native_frames(spec['asset'],spec['source_sha256'])
                    if accepted is None:
                        print(json.dumps({'state':'native_pg_baseline_pending','asset':spec['asset']}),flush=True)
                    if accepted:
                        reused+=1
                        print(json.dumps({'state':'native_pg_frames_reused','asset':spec['asset'],'frames':len(accepted)}),flush=True)
                        continue
                    stage='gpu_decode'
                    frame=daft.from_pylist([{'spec':json.dumps(spec)}])
                    result=json.loads(frame.select(decoder.extract(frame['spec']).alias('decoded')).to_arrow().to_pylist()[0]['decoded'])
                    stage='retain_frames';mkdirs(directory)
                    for row in result['frames']:
                        raw=base64.b64decode(row.pop('jpeg'))
                        if hashlib.sha256(raw).hexdigest()!=row['sha256']:raise ValueError('gpu_frame_transfer_changed')
                        row['file']=str(row['pts'])+'.jpg'
                        with sftp.open(directory+'/'+row['file']+'.partial','wb') as stream:stream.write(raw)
                        sftp.posix_rename(directory+'/'+row['file']+'.partial',directory+'/'+row['file'])
                    result.update(asset=spec['asset'],source_version=spec['source_version'],profile=profile,
                                  code_sha256=pins,canonical_acceptance=False,index_publication=False)
                    # A metadata outage after decoding must not repeat GPU work.
                    # This proposal still needs fresh authority/custody validation.
                    with sftp.open(directory+'/provisional.partial','wb') as stream:
                        stream.write(json.dumps(result,sort_keys=True).encode())
                    sftp.posix_rename(directory+'/provisional.partial',directory+'/provisional.json')
                    stage='source_authority'
                    receipt=call({'action':'commit','receipt':result,'directory':directory,'gpu_image':os.environ['DAFT_GPU_IMAGE']})
                    result=receipt.pop('accepted_receipt')
                    stage='postgres_append'
                    publication=publish(result,receipt)
                    completed+=1
                    print(json.dumps({'state':'gpu_frames_retained','asset':spec['asset'],'frames':len(result['frames']),
                        'keyframes':sum(r['is_key_frame'] for r in result['frames']),'executor':result['executor'],
                        'hardware_decode':result['hardware_decode'],'receipt':receipt,'postgres':publication}),flush=True)
                except Exception as error:
                    # Retain actionable errors without leaking libpq credentials.
                    detail=str(error)
                    for value in (os.environ.get('PGPASSWORD',''),quote(os.environ.get('PGPASSWORD',''),safe='')):
                        if value:detail=detail.replace(value,'<redacted>')
                    detail=re.sub(r'postgres(?:ql)?://[^\s\"\'<>]+','<database connection>',detail)
                    failures.append({'asset':spec['asset'],'stage':stage,'reason':type(error).__name__,'detail':detail[-4000:]})
                    print(json.dumps({'state':'source_retry',**failures[-1]}),flush=True)
                    if isinstance(error,(ray.exceptions.ActorDiedError,ray.exceptions.RaySystemError,ConnectionError)):
                        raise SystemExit('ray_execution_lost_restart_required') from None
            print(json.dumps({'state':'scan_complete','videos':len(packet['videos']),'fresh':completed,'reused':reused,'failures':failures}),flush=True)
        try:
            print(json.dumps({'state':'progress_metrics_exported',**export_progress()}),flush=True)
        except Exception as error:
            print(json.dumps({'state':'progress_metrics_retry','reason':type(error).__name__}),flush=True)
        time.sleep(120)


if __name__=='__main__':main()
