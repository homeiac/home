"""Read canonical incomplete video identities and retained-source pins on Piglet."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import os
import shlex


def producer_images():
    """Bind cached GPU evidence to the actual pinned container image and pod UID."""
    command=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
        '--request-timeout=15s','-n','claudecodeui','get','pods','-l',
        'app.kubernetes.io/instance=household-video-daft,app.kubernetes.io/component=gpu-worker','-o','json']
    pods=json.loads(subprocess.check_output(command,timeout=20))['items']
    return {p['metadata']['name']:{'image':next(c['image'] for c in p['spec']['containers'] if c['name']=='ray-worker'),
        'uid':p['metadata']['uid']} for p in pods}


def find_saved(root,version,pins,image,live):
    """Reuse decoder-compatible frames after management-only code changes."""
    candidates=list(root.glob('*/receipt.json'))+list(root.glob('*/provisional.json'))
    for path in candidates:
        try:
            value=json.loads(path.read_bytes())
            actual=value.get('producer_image') or live.get(value.get('executor'),{}).get('image')
            if value['source_version']!=version or actual!=image:continue
            if value.get('av')!='17.0.1' or any(value.get('code_sha256',{}).get(k)!=v for k,v in pins.items()):continue
            verify_saved(path.parent,value)
            return path,value
        except (OSError,ValueError,KeyError):continue
    return None


def verify_saved(directory, value):
    """Reject a cached receipt if even one retained frame is missing or changed."""
    if value.get('hardware_decode') is not True or not value.get('frames'):
        raise ValueError('invalid_saved_decode')
    for frame in value['frames']:
        path=directory/frame['file']
        if path.parent.resolve()!=directory.resolve():raise ValueError('frame_path_scope')
        with path.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=frame['sha256']:
                raise ValueError('frame_custody')
    return value


def main():
    packet=json.loads(sys.stdin.readline())
    state=Path('/var/lib/household-video/coordinator-v1')
    cfg=json.loads((state/'provider-config.json').read_bytes())
    if packet.get('action')=='commit':
        receipt=packet['receipt'];directory=Path(packet['directory'])
        if not directory.resolve().is_relative_to(Path('/var/lib/household-video-daft/keyframe-evidence')):
            raise ValueError('evidence_directory_scope')
        environment=subprocess.check_output(['systemctl','show','household-video-index.service','--property=Environment','--value'],text=True)
        paths=next((v.split('=',1)[1] for v in shlex.split(environment) if v.startswith('PYTHONPATH=')),None)
        if not paths:raise ValueError('native_owner_environment_missing')
        for path in reversed(paths.split(os.pathsep)):sys.path.insert(0,path)
        sys.path.insert(0,cfg['native_release']['path'])
        from photo_geometry.chunk_owner_client import Owner
        owner=Owner(cfg['owner'])
        try:
            if owner.context['current_version'](receipt['asset'])!=receipt['source_version']:
                raise ValueError('source_authority_changed')
        finally:owner.close()
        if receipt['hardware_decode'] is not True or receipt['backend']!='cuda-nvdec':
            raise ValueError('hardware_decode_required')
        accepted=directory/'receipt.json'
        if accepted.exists() and not receipt.get('producer_image'):
            prior=json.loads(accepted.read_bytes())
            if prior.get('producer_image'):
                if any(prior.get(k)!=receipt.get(k) for k in ('asset','source_version','frames','code_sha256')):
                    raise ValueError('accepted_receipt_changed')
                receipt=prior
        if not receipt.get('producer_image'):
            proof=producer_images().get(receipt['executor'])
            if not proof or proof['image']!=packet['gpu_image']:raise ValueError('producer_image_not_verified')
            receipt.update(producer_image=proof['image'],producer_pod_uid=proof['uid'],
                custody_validator=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
        if receipt['producer_image']!=packet['gpu_image']:raise ValueError('producer_image_changed')
        verify_saved(directory,receipt)
        for frame in receipt['frames']:
            path=directory/frame['file']
            if path.parent.resolve()!=directory.resolve():raise ValueError('frame_path_scope')
            with path.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest()!=frame['sha256']:raise ValueError('frame_custody')
                os.fsync(stream.fileno())
        raw=json.dumps(receipt,sort_keys=True).encode();temporary=directory/'receipt.partial'
        with temporary.open('wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
        temporary.replace(directory/'receipt.json')
        fd=os.open(directory,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
        print(json.dumps({'committed':str(directory/'receipt.json'),'sha256':hashlib.sha256(raw).hexdigest(),'accepted_receipt':receipt}));return
    runtime=Path(json.loads((state/'relocation/source-closed.json').read_bytes())['runtime'])
    journal=json.loads((Path(cfg['root'])/'schedule/scheduler.json').read_bytes())
    probe=Path('/var/tmp/household-video-decoder-1baa4ab43583a6c9/ffprobe')
    rows=[];seen=set();failures=[]
    live=producer_images() if packet.get('reuse_code_sha256') else {}
    with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        for parent in journal['parents']:
            enrollment=parent.get('enrollment')
            if not enrollment:continue
            plan=enrollment['plan'];asset=plan['asset']
            if asset in seen:continue
            job=db.execute('SELECT state,source_version,evidence_manifest FROM jobs WHERE asset=?',(asset,)).fetchone()
            if not job or job[0] not in ('pending','running') or job[1]!=plan['source_version']:continue
            if packet.get('asset') and packet['asset']!=asset:continue
            # Never repeat extraction for a source with already accepted pieces.
            if any(c.get('accepted') for c in parent['children']):continue
            seen.add(asset)
            source=Path(enrollment['source'])
            source_root=Path('/var/lib/household-video-daft/keyframe-evidence')/asset/plan['source_sha256']
            compatible=find_saved(source_root,job[1],packet['reuse_code_sha256'],packet['gpu_image'],live) if packet.get('reuse_code_sha256') else None
            if compatible:
                saved,value=compatible
                rows.append({'asset':asset,'reused':True,'receipt':str(saved),'frames':len(value['frames']),'source_version':job[1]})
                continue
            directory=Path('/var/lib/household-video-daft/keyframe-evidence')/asset/plan['source_sha256']/packet['profile']
            saved=directory/'receipt.json'
            if not saved.exists():saved=directory/'provisional.json'
            if saved.is_file():
                value=json.loads(saved.read_bytes())
                if value['source_version']==job[1] and value['hardware_decode'] is True:
                    try:verify_saved(directory,value)
                    except (ValueError,OSError):pass
                    else:
                        rows.append({'asset':asset,'reused':True,'receipt':str(saved),'frames':len(value['frames']),
                            'source_version':job[1]});continue
            try:
                with source.open('rb') as stream:pin=hashlib.file_digest(stream,'sha256').hexdigest()
                if pin!=plan['source_sha256']:raise ValueError('retained_source_changed')
                metadata=json.loads(subprocess.check_output([str(probe),'-v','error','-select_streams','v:0','-show_streams','-of','json',str(source)],timeout=20))['streams'][0]
            except (OSError,ValueError,subprocess.SubprocessError) as error:
                failures.append({'asset':asset,'reason':type(error).__name__});continue
            # This path is mounted read-only on the GPU worker. Verify its
            # complete content digest there, not just its original filename.
            version=json.loads(job[1])
            original=version[0]
            if not original.startswith('/external/gphotos/'):
                raise ValueError('source_original_scope')
            rows.append({'asset':asset,'source_version':job[1],'source_path':str(source),'worker_source':original,
                'source_sha256':pin,'duration':plan['duration'],'origin_pts':plan['origin_pts'],
                'time_base':plan['time_base'],'metadata':metadata,'canonical_claim_mutations':0})
    print(json.dumps({'videos':rows,'failures':failures}))


if __name__=='__main__':main()
