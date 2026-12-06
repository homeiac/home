"""Look up completed photo-backfill receipts from the monitored campaign."""

import inspect
import json
from pathlib import Path
import subprocess

from .context import KUBECTL
from . import receipts


def photo_receipts(root, manifest: dict) -> dict:
    """Read completed photo/frame work from this campaign's exact durable receipts."""
    photos = {}
    for row in manifest['face_candidates']:
        folder = root/'faces'/row['asset']
        for name in ('readback.json','after-visibility.json'):
            path = folder/name
            if not path.is_file():
                continue
            result = json.loads(path.read_bytes())
            if result['asset'] != row['asset']:
                raise ValueError('face_receipt_owner')
            synced = folder/'identity-sync.json'
            identity_sync = (synced.is_file() and
                json.loads(synced.read_bytes()).get('detection_evidence_unchanged') is True)
            ids = set(row['frame_assets'])
            for frame in result['frames']:
                if frame['id'] in ids and frame['visibility'] == 'timeline':
                    photos[(row['asset'],frame['id'])] = {
                        'asset':frame['id'],'video_asset':row['asset'],
                        'identity_sync_confirmed_for_video':identity_sync,
                        'state':'timeline_visibility_verified',
                        'immich_url':'https://immich.app.home.panderosystems.com/photos/'+frame['id']}
            break
    return {'frame_photos':list(photos.values()),'campaign_videos_in_face_scope':len(manifest['face_candidates'])}


def completed_photos(profile: str) -> dict:
    """Read the same deployment and profile the dashboard observes."""
    if receipts.enabled():
        return receipts.photos(profile)
    command = subprocess.run(['systemctl','show','video-backfill-health.service','-p','ExecStart',
                              '--value'],capture_output=True,text=True,check=True,timeout=10).stdout
    config_paths = [Path(part) for part in command.split()
                    if part.startswith('/') and part.endswith('/backfill-config.json')]
    if len(config_paths) != 1:
        raise ValueError('dashboard_backfill_config_unavailable')
    config = json.loads(config_paths[0].read_bytes())
    if config['profile'] != profile:
        raise ValueError('dashboard_backfill_profile_mismatch')
    pods = json.loads(subprocess.check_output(KUBECTL+['get','pods','-n','claudecodeui',
        '-l','app=video-codex-agent','-o','json'],timeout=35))['items']
    pod = next(x['metadata']['name'] for x in pods if x['status']['phase']=='Running'
               and x['spec'].get('nodeName')=='k3s-vm-pumped-piglet-gpu')
    code = ('import json,sys\nfrom pathlib import Path\n'+inspect.getsource(photo_receipts)
            +'\np=json.load(sys.stdin);print(json.dumps(photo_receipts(Path(p["output"]),p["manifest"])))')
    result = subprocess.check_output(KUBECTL+['exec','-i','-n','claudecodeui',pod,
        '-c','implementer','--','python3','-c',code],input=json.dumps(config).encode(),timeout=40)
    return json.loads(result)
