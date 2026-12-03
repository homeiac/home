"""Read canonical incomplete video identities and retained-source pins on Piglet."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import os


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
        sys.path.insert(0,cfg['native_release']['path'])
        from photo_geometry.chunk_owner_client import Owner
        owner=Owner(cfg['owner'])
        try:
            if owner.context['current_version'](receipt['asset'])!=receipt['source_version']:
                raise ValueError('source_authority_changed')
        finally:owner.close()
        if receipt['hardware_decode'] is not True or receipt['backend']!='cuda-nvdec':
            raise ValueError('hardware_decode_required')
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
        print(json.dumps({'committed':str(directory/'receipt.json'),'sha256':hashlib.sha256(raw).hexdigest()}));return
    runtime=Path(json.loads((state/'relocation/source-closed.json').read_bytes())['runtime'])
    journal=json.loads((Path(cfg['root'])/'schedule/scheduler.json').read_bytes())
    probe=Path('/var/tmp/household-video-decoder-1baa4ab43583a6c9/ffprobe')
    rows=[];seen=set();failures=[]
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
