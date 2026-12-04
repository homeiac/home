"""Freeze a worker-only recovery revision without changing model/source profiles."""
import argparse
import hashlib
import json
from pathlib import Path
from rollout_io import seal
from rollout_contract import encoded

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);a=p.parse_args()
    config=json.loads(a.config.read_bytes());old=a.config.parent;here=Path(__file__).resolve().parent
    raw=(here/'rollout_worker.py').read_bytes();revision=hashlib.sha256(raw).hexdigest()
    root=old/'worker-revisions'/revision
    for name,sha in config['code_files'].items():
        content=raw if name=='rollout_worker.py' else (old/name).read_bytes()
        if name!='rollout_worker.py' and hashlib.sha256(content).hexdigest()!=sha:raise ValueError('prior_release_changed')
        seal(root/name,content)
    config['code_files']['rollout_worker.py']=revision;config['worker_revision']=revision
    seal(root/'worker-config.json',encoded(config))
    print(root/'worker-config.json')
