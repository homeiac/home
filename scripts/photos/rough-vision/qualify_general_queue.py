"""Freeze and run isolated PG qualification through the existing Piglet route."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess

from enrichment_client import INSTALL, remote, ssh
from enrichment_repository import digest, encoded
from rollout_io import seal

FILES = ('enrichment_repository.py','enrichment_server.py','enrichment_keys.sql',
         'test_enrichment_keys_pg.py','general_scale_queue.py','general_summary_revision.py','test_general_scale_pg.py',
         'rollout_store.py','rollout_contract.py')


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    config = json.loads(args.config.read_bytes())
    files = {name:Path(__file__).with_name(name).read_text() for name in FILES}
    for name,value in files.items():
        if name.endswith('.py'):
            compile(value,name,'exec')
        seal(args.output/name,value.encode())
    release = remote('pumped-piglet',INSTALL,{'files':files,'digest':digest(files)})
    seal(args.output/'release.json',encoded(release))
    result = subprocess.run(ssh('pumped-piglet') + [shlex.join([
        config['server_python'],release['root']+'/test_general_scale_pg.py'])],
        text=True,capture_output=True,timeout=120)
    seal(args.output/'execution.json',encoded({'exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr}))
    print(json.dumps({'output':str(args.output),'exit':result.returncode,'stdout':result.stdout,'stderr':result.stderr}))
    if result.returncode:
        raise RuntimeError('general_queue_qualification_failed')


if __name__ == '__main__':
    main()
