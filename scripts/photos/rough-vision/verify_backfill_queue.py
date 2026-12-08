"""Run real PostgreSQL ownership/replay counterexamples in disposable schemas."""
import argparse
import json
from pathlib import Path
from enrichment_client import INSTALL,remote
from enrichment_repository import encoded,digest
from rollout_io import seal

RUN=r'''
import json,subprocess,sys
p=json.load(sys.stdin)
r=subprocess.run([p['python'],p['root']+'/test_general_scale_pg.py'],capture_output=True,text=True,timeout=90)
print(json.dumps({'exit':r.returncode,'stdout':r.stdout,'stderr':r.stderr}))
'''

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    files={n:Path(__file__).with_name(n).read_text() for n in (
        'test_general_scale_pg.py','test_enrichment_keys_pg.py','general_scale_queue.py','general_summary_revision.py',
        'enrichment_repository.py','enrichment_server.py','enrichment_keys.sql',
        'rollout_store.py','rollout_contract.py')}
    release=remote('pumped-piglet',INSTALL,{'files':files,'digest':digest(files)})
    plan=json.loads(args.plan.read_bytes())
    result=remote('pumped-piglet',RUN,{'root':release['root'],'python':plan['transport_config']['server_python']})
    seal(args.output,encoded({'release':release,**result}))
    print(json.dumps(result))
    if result['exit']:raise SystemExit(result['exit'])
