#!/usr/bin/env python3
"""Provision dedicated reader roles, private secrets and the receipt exporter.

Operator-only utility. Secrets travel over stdin and stay in a mode-0700 state
folder; they are never command arguments or printed. Existing roles are not rotated.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import ssh
KUB=['kubectl','--request-timeout=30s']
if os.environ.get('K3S_API'): KUB += ['--server='+os.environ['K3S_API']]


def run(command, data=None, timeout=60):
    """Capture sensitive subprocess output and expose only the operation's failure."""
    result=subprocess.run(command,input=data,text=True,capture_output=True,timeout=timeout)
    if result.returncode:
        reason=next((x for x in ('TLS handshake timeout','error dialing backend','Connection refused','timed out','password authentication failed','permission denied','ERROR:') if x in result.stderr),'unspecified')
        raise RuntimeError('operator_command_failed:'+command[0]+':'+str(result.returncode)+':'+reason)
    return result.stdout


def database(namespace,target,user,name,sql):
    """Execute transactional provisioning as the existing database operator."""
    return run(KUB+['exec','-i','-n',namespace,target,'--','psql','-XqAt','-v','ON_ERROR_STOP=1','-U',user,'-d',name],sql)


def create_secret(secret):
    """Resume safely when an identical operator-owned Secret already exists."""
    name=secret['metadata']['name']
    current=run(KUB+['get','secret',name,'-n','video-summary','--ignore-not-found','-o','json'])
    wanted=secret.get('data') or {key:base64.b64encode(value.encode()).decode() for key,value in secret['stringData'].items()}
    if current:
        if json.loads(current).get('data')!=wanted:
            raise ValueError('existing_secret_differs_requires_operator_review:'+name)
        return
    run(KUB+['create','-f','-'],json.dumps(secret))


def main():
    """Run explicit resumable phases without touching existing service units."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['roles','secret','exporter'])
    parser.add_argument('--state',type=Path,required=True)
    args=parser.parse_args()
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    args.state.mkdir(parents=True,exist_ok=True,mode=0o700)
    os.chmod(args.state,0o700)
    statefile=args.state/'state.json'
    if statefile.exists():
        state=json.loads(statefile.read_text())
    else:
        state={key:secrets.token_hex(32) for key in ('reader','immich','publisher','consumer')}
        fd=os.open(statefile,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump(state,f)
    if args.phase=='roles':
        for ns,target,user,dbname,file,roles in [
            ('database','postgres-postgresql-0','postgres','photo_enrichment','roles.sql',{'video_summary_reader':'reader','video_summary_publisher':'publisher'}),
            ('immich-pilot','deploy/immich-postgres','immich','immich','immich-role.sql',{'video_summary_reader':'immich'})]:
            marker=args.state/(dbname+'.provisioned')
            if marker.exists():continue
            existing=database(ns,target,user,dbname,"SELECT count(*) FROM pg_roles WHERE rolname='video_summary_reader';")
            if existing.strip()!='0':raise ValueError('existing_reader_requires_operator_review')
            sql='BEGIN;\n'+(HERE/'kubernetes'/file).read_text()
            for role,key in roles.items():sql+=f"\nALTER ROLE {role} PASSWORD '{state[key]}';"
            database(ns,target,user,dbname,sql+'\nCOMMIT;')
            marker.touch(mode=0o600)
        print('Dedicated database roles provisioned')
    elif args.phase=='secret':
        config='''[photo_pipeline]
host=postgres-postgresql.database.svc.cluster.local
port=5432
dbname=photo_enrichment
user=video_summary_reader
sslmode=prefer
[immich_reader]
host=immich-postgres.immich-pilot.svc.cluster.local
port=5432
dbname=immich
user=video_summary_reader
sslmode=prefer
'''
        passfile=f"postgres-postgresql.database.svc.cluster.local:5432:photo_enrichment:video_summary_reader:{state['reader']}\nimmich-postgres.immich-pilot.svc.cluster.local:5432:immich:video_summary_reader:{state['immich']}\n"
        secret={'apiVersion':'v1','kind':'Secret','metadata':{'name':'video-summary-access','namespace':'video-summary'},'type':'Opaque','stringData':{'pg_service.conf':config,'pgpass':passfile,'consumer-token':state['consumer']}}
        # This operator-owned Secret is deliberately outside Git and Flux's inventory.
        create_secret(secret)
        registry=json.loads(run(KUB+['get','secret','ghcr-credentials','-n','claudecodeui','-o','json']))
        registry={'apiVersion':'v1','kind':'Secret','metadata':{'name':'ghcr-credentials','namespace':'video-summary'},'type':registry['type'],'data':registry['data']}
        create_secret(registry)
        token=args.state/'consumer-token' ;token.write_text(state['consumer']);token.chmod(0o600)
        print('Private reader secret created; consumer token saved in the state directory')
    else:
        files={str(p.relative_to(HERE)):p.read_text() for p in [HERE/'export_receipts.py',*sorted((HERE/'video_summary_service').glob('*.py'))]}
        release=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
        packet={'files':files,'release':release,'password':state['publisher'],
                'units':{p.name:p.read_text() for p in (HERE/'kubernetes').glob('video-summary-receipts.*')}}
        code=r'''
import json,os,pathlib,subprocess,sys
p=json.load(sys.stdin);root=pathlib.Path('/opt/video-summary-receipts');release=root/'releases'/p['release']
release.mkdir(parents=True,exist_ok=True)
for name,content in p['files'].items():
 f=release/name;f.parent.mkdir(exist_ok=True);f.write_text(content)
config=pathlib.Path('/etc/video-summary-receipts');config.mkdir(mode=0o700,exist_ok=True)
(config/'pg_service.conf').write_text('[receipt_publisher]\nhost=postgres.app.home.panderosystems.com\nport=5432\ndbname=photo_enrichment\nuser=video_summary_publisher\nsslmode=prefer\n')
passfile=config/'pgpass';passfile.write_text('postgres.app.home.panderosystems.com:5432:photo_enrichment:video_summary_publisher:'+p['password']+'\n');passfile.chmod(0o600)
link=root/'current'
if link.exists() or link.is_symlink():
 old=os.readlink(link);(root/'previous-release').write_text(old)
 link.unlink()
link.symlink_to(release)
for name,content in p['units'].items():
 f=pathlib.Path('/etc/systemd/system')/name
 if f.exists():
  backup=root/'unit-backups'/p['release'];backup.mkdir(parents=True,exist_ok=True);(backup/name).write_bytes(f.read_bytes())
 f.write_text(content)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','--now','video-summary-receipts.timer'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
subprocess.run(['systemctl','start','--no-block','video-summary-receipts.service'],check=True)
print('Receipt exporter installed; original reader and workers unchanged')
'''
        host_command=[x.replace('ConnectTimeout=5','ConnectTimeout=30') for x in ssh('pumped-piglet')]
        print(run(host_command+[shlex.join(['/usr/bin/python3','-c',code])],json.dumps(packet)))


if __name__=='__main__':main()
