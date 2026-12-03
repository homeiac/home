"""Stage/migrate or activate the immutable PG index bundle on Piglet.

Normal steady-state reconciliation is the Flux-managed video-index installer.
This operator starts only the same server-owned migration path while the old
indexer remains running. No source/worker/claim service is stopped.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent/'server-migration'))
from start_handoff import remote


def packet(root):
    bundle=root/'gitops/clusters/homelab/apps/photo-enrichment/video-index-worker'
    values={p.name:p.read_text() for p in bundle.glob('*.py') if not p.name.startswith('test_')}
    values['postgres_schema.sql']=(bundle/'postgres_schema.sql').read_text()
    values['postgres_client_wheels.json']=(bundle/'postgres_client_wheels.json').read_text()
    return {'source':values['indexer.py'],'sha256':hashlib.sha256(values['indexer.py'].encode()).hexdigest(),
            'selection':values['selection_patch.py'],'selection_sha256':hashlib.sha256(values['selection_patch.py'].encode()).hexdigest(),
            'performance':values['performance_patch.py'],'performance_sha256':hashlib.sha256(values['performance_patch.py'].encode()).hexdigest(),
            'pg_files':{n:values[n] for n in ('postgres_indexer.py','pg_index.py','postgres_schema.sql','pg_client.py','postgres_client_wheels.json')}}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('stage','activate'))
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[2];data=packet(root);data['stage_only']=args.mode=='stage'
    source=root/'gitops/clusters/homelab/apps/photo-enrichment/video-index-worker/install.py'
    tree=ast.parse(source.read_text());code=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='remote' for t in n.targets))
    value=remote('pumped-piglet',code,data)
    path=Path('/private/tmp/video-postgres-'+args.mode+'.json');path.write_text(json.dumps(value));print(json.dumps(value))

if __name__=='__main__':main()
