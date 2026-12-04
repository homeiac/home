"""Continue native face indexing independently of the GPU, using retained frames."""
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from source_inputs import database
from publish_result import durable, publish


def face_state(asset: str, version: str, status: str, reason=None) -> None:
    with database() as db:
        db.execute('''UPDATE household_video_action_sources SET face_source_version=%s,face_status=%s,
            face_reason=%s,face_updated_at=%s WHERE asset=%s AND source_version=%s''',
            (version, status, reason, time.time(), asset, version))


def main(root: Path) -> None:
    lock = (root/'face-dispatch.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with database() as db:
        for column, kind in (('face_source_version', 'text'), ('face_status', 'text'), ('face_reason', 'text'), ('face_updated_at', 'double precision')):
            db.execute('ALTER TABLE household_video_action_sources ADD COLUMN IF NOT EXISTS '+column+' '+kind)
    while True:
        with database() as db:
            records = db.execute('''SELECT r.asset,r.source_version,r.evidence,s.run_path FROM household_video_current_actions r
                LEFT JOIN household_video_action_sources s ON s.asset=r.asset ORDER BY r.observed''').fetchall()
        for asset, version, evidence, run_path in records:
            coverage = evidence['native_face_coverage']
            if coverage['selected_frames'] == coverage['total_frames'] and coverage.get('native_progress', {}).get('complete'):
                face_state(asset, version, 'complete')
                continue
            # The first canary predates source-dispatch rows; keep its exact receipt.
            config = json.loads((root/'config.json').read_bytes())
            run_path = run_path or config.get('retained_runs', {}).get(asset)
            if not run_path:
                continue
            folder = root/'face-runs'/(asset+'-'+hashlib.sha256(version.encode()).hexdigest()[:16])
            folder.mkdir(parents=True, exist_ok=True)
            if (folder/'error.json').exists() and time.time()-(folder/'error.json').stat().st_mtime < 3600:
                continue
            durable(folder/'packet.json', {'canary_root': run_path, 'all_retained_frames': True})
            seed = config.get('face_registries', {}).get(asset)
            target = folder/'faces'/(asset+'.json')
            if seed and not target.exists():
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(seed, target)
            try:
                face_state(asset, version, 'running')
                (root/'face-active.json').write_text(json.dumps({'stage': 'native_face_indexing', 'backend': 'immich',
                    'worker': 'piglet-daft-native/immich', 'asset': asset, 'observed': time.time(), 'registry': str(target)}))
                with (folder/'run.log').open('a') as log:
                    subprocess.run(['/var/lib/household-video-daft/venv/bin/python', str(Path(__file__).parent/'native_faces.py'), str(folder)],
                                   check=True, stdout=log, stderr=subprocess.STDOUT)
                receipt = json.loads((folder/'native-faces.json').read_bytes())
                publication = folder/('publication-'+hashlib.sha256((folder/'native-faces.json').read_bytes()).hexdigest()[:16])
                readback = publish(Path(run_path), publication, folder/'native-faces.json', root/'openlabel-schema.json')
                face_state(asset, version, 'complete' if receipt['native_progress']['complete'] else 'partial')
                print(json.dumps({'asset': asset, 'face_readback': readback['native_face_coverage'], 'result': readback['result_sha256']}), flush=True)
            except Exception as error:
                face_state(asset, version, 'failed', type(error).__name__+': '+str(error)[:350])
                (folder/'error.json').write_text(json.dumps({'observed': time.time(), 'error': type(error).__name__, 'detail': str(error)[:500]}))
                print(json.dumps({'asset': asset, 'error': type(error).__name__, 'detail': str(error)[:500]}), flush=True)
            finally:
                (root/'face-active.json').write_text(json.dumps({'stage': 'idle', 'backend': 'immich',
                    'worker': 'piglet-daft-native/immich', 'observed': time.time()}))
        time.sleep(30)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
