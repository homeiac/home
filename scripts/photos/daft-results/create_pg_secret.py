"""Create a dedicated Daft credential encrypted with the repository's public age key.

Plaintext exists only in this process and SOPS stdin; it is never written to a
file or printed. Both namespace-scoped copies contain the same dedicated role
credential. Existing encrypted credentials are never rotated implicitly.
"""
import json
from pathlib import Path
import secrets
import subprocess
import yaml

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
DEST=ROOT/'gitops/clusters/homelab/apps/photo-enrichment/daft'

if __name__=='__main__':
    paths={ns:DEST/('pg-'+ns+'.sops.yaml') for ns in ('database','claudecodeui')}
    if any(path.exists() for path in paths.values()):
        if not all(path.exists() for path in paths.values()):raise ValueError('incomplete_encrypted_credential_pair')
        raise SystemExit('Existing encrypted credential pair retained')
    recipient=yaml.safe_load((ROOT/'.sops.yaml').read_text())['creation_rules'][-1]['age']
    value=secrets.token_urlsafe(40);encrypted={}
    for namespace,path in paths.items():
        doc={'apiVersion':'v1','kind':'Secret','metadata':{'name':'household-video-daft-pg','namespace':namespace},
             'type':'Opaque','stringData':{'password':value}}
        result=subprocess.run(['sops','encrypt','--input-type','json','--output-type','yaml',
            '--encrypted-regex','^(data|stringData)$','--age',recipient,'--filename-override',str(path)],
            input=json.dumps(doc),text=True,capture_output=True)
        if result.returncode:raise RuntimeError(result.stderr.replace(value,'<redacted>'))
        if value in result.stdout:raise ValueError('unencrypted_secret_output')
        encrypted[path]=result.stdout
    for path,raw in encrypted.items():path.write_text(raw)
    print('Created two SOPS-encrypted dedicated Daft credentials')
