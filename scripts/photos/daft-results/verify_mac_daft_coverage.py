"""Prove local macOS Daft execution over the actual retained coverage snapshot."""
import hashlib
import json
from pathlib import Path
import platform
import socket
import sys
import time

import daft

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote

SAVE = r'''import hashlib,json,pathlib,sys,time
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/evidence-coverage/mac-daft-checks');root.mkdir(parents=True,exist_ok=True)
raw=json.dumps(p,sort_keys=True).encode();path=root/(hashlib.sha256(raw).hexdigest()+'.json');path.write_bytes(raw)
print(json.dumps({'receipt':str(path),**p}))'''

if __name__ == '__main__':
    path = Path('/private/tmp/video-coverage-mac-proof.json')
    raw = path.read_bytes()
    report = json.loads(raw)
    rows = [{k:r[k]['state'] for k in ('frames','joints','actions')} | {'asset':r['asset']} for r in report['videos']]
    df = daft.from_pylist(rows)
    groups = df.groupby('frames','joints','actions').agg(daft.col('asset').count().alias('videos')).to_arrow().to_pylist()
    if sum(r['videos'] for r in groups) != len(rows):
        raise ValueError('mac_daft_coverage_count')
    proof = {'observed':time.time(),'daft':daft.__version__,'platform':platform.system(),
             'machine':platform.machine(),'host':socket.gethostname(),'input_sha256':hashlib.sha256(raw).hexdigest(),
             'videos':len(rows),'groups':groups,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
             'model_calls':0,'video_decodes':0,'execution':'local_mac_optional_worker_not_linux_ray_member'}
    result = remote('pumped-piglet', SAVE, proof)
    Path('/private/tmp/video-coverage-mac-daft.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
