#!/usr/bin/env python3
"""Provision the library-only writer and extend the private runtime Secret."""
import argparse,base64,json,os,secrets
from pathlib import Path
from provision_k8s import HERE,KUB,database,run
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--state',type=Path,required=True);args=p.parse_args()
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
statefile=args.state/'state.json';state=json.loads(statefile.read_text())
if 'librarian' not in state:
    state['librarian']=secrets.token_hex(32)
    statefile.write_text(json.dumps(state));statefile.chmod(0o600)
marker=args.state/'query-registry.provisioned'
if not marker.exists():
    if database('database','postgres-postgresql-0','postgres','photo_enrichment',"SELECT count(*) FROM pg_roles WHERE rolname='video_summary_librarian';").strip()!='0':
        raise ValueError('existing_librarian_requires_operator_review')
    sql='BEGIN;\n'+(HERE/'kubernetes'/'query-registry.sql').read_text()+"\nALTER ROLE video_summary_librarian PASSWORD '"+state['librarian']+"';\nCOMMIT;"
    database('database','postgres-postgresql-0','postgres','photo_enrichment',sql)
    marker.touch(mode=0o600)
secret=json.loads(run(KUB+['get','secret','video-summary-access','-n','video-summary','-o','json']))
content={key:base64.b64decode(value).decode() for key,value in secret['data'].items()}
config='''[query_library]
host=postgres-postgresql.database.svc.cluster.local
port=5432
dbname=photo_enrichment
user=video_summary_librarian
sslmode=prefer
'''
if '[query_library]' not in content['pg_service.conf']:
    backup=args.state/'reader-secret-before-query-registry.json';backup.write_text(json.dumps(secret));backup.chmod(0o600)
    content['pg_service.conf']+=config
    content['pgpass']+='postgres-postgresql.database.svc.cluster.local:5432:photo_enrichment:video_summary_librarian:'+state['librarian']+'\n'
    secret['data']={key:base64.b64encode(value.encode()).decode() for key,value in content.items()}
    run(KUB+['replace','-f','-'],json.dumps(secret))
print('Query library role and private config provisioned; media reader grants unchanged')
