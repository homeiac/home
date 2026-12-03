"""Recover one unchanged pre-transport claim bound to both closed native cutovers.

No timeout inference: requires exact SHA-bound queue snapshots, old-writer closure,
fresh source authority, no remote request, no parent/body evidence, and a fresh
old-host stop fence. Uses the existing single-claim native recovery CAS only.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import uuid


def validate_cutovers(claim, started, migration, closed, archived, pins):
    """Bind this exact generation to each positively closed source snapshot."""
    if (migration.get('schema')!='native-video-server-handoff-v1'
            or migration.get('old_writers_reaped') is not True
            or migration.get('new_host')!='still-fawn'
            or closed.get('schema')!='video-coordinator-host-handoff-v1'
            or closed.get('old_writers_reaped') is not True
            or closed.get('source_host')!='still-fawn'
            or closed.get('destination')!='pumped-piglet.maas'
            or not started<migration['observed']<closed['observed']
            or pins!=[migration['queue_sha256'],closed['queue_sha256']]
            or len(archived)!=2 or any(rows!=[claim] for rows in archived)):
        raise ValueError('exact_closed_cutover_claim_required')


SOURCE=r'''import json,os,pathlib,subprocess,sys,time
p=json.loads(sys.argv[1]);marker=pathlib.Path('/etc/household-video/coordinator-relocated')
if not marker.is_file() or 'pumped-piglet.maas' not in marker.read_text():raise ValueError('source_stop_fence_missing')
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if boot!=p['boot']:raise ValueError('source_boot_changed')
units={}
for name in ('chunks','mac-dispatch','adopter','source','index','source-recovery'):
 unit='household-video-'+name+'.service';raw=subprocess.check_output(['systemctl','show',unit,'-p','MainPID','-p','ActiveState'],text=True);value=dict(v.split('=',1) for v in raw.splitlines())
 if value.get('MainPID')!='0' or value.get('ActiveState') not in ('inactive','failed'):raise ValueError('old_source_writer_active')
 units[unit]=value
ancestors=set();pid=os.getpid()
while pid>1 and pid not in ancestors:
 ancestors.add(pid);pid=int((pathlib.Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()[1])
for proc in pathlib.Path('/proc').iterdir():
 if not proc.name.isdigit() or int(proc.name) in ancestors:continue
 try:raw=(proc/'cmdline').read_bytes()
 except (FileNotFoundError,ProcessLookupError):continue
 if any(value.encode() in raw for value in (p['runtime'],'/var/lib/household-video/coordinator-v1',p['attempt'])):raise ValueError('source_runtime_process_remains')
print(json.dumps({'observed':time.time(),'boot':boot,'units':units,'old_runtime_processes':[]}))'''


def execute(asset,apply):
    if os.uname().nodename!='pumped-piglet':raise ValueError('piglet_required')
    state=Path('/var/lib/household-video/coordinator-v1');cfgraw=(state/'provider-config.json').read_bytes();cfg=json.loads(cfgraw)
    migration_raw=(state/'migration.json').read_bytes();migration=json.loads(migration_raw)
    active_raw=(state/'ACTIVE').read_bytes()
    if json.loads(active_raw)['migration_sha256']!=hashlib.sha256(migration_raw).hexdigest():raise ValueError('migration_pin')
    closedraw=(state/'relocation/source-closed.json').read_bytes();closed=json.loads(closedraw)
    sys.path.insert(0,cfg['dispatch_release']['path'])
    from photo_geometry.chunk_owner_client import Owner
    from photo_geometry.chunk_guard import save
    from photo_geometry.remote_transport import Transport,Target
    from recover_legacy_claims import release_exact
    owner=Owner(cfg['owner']);q=owner.context['queue'];runtime=q.path.parent
    folder=state/'pretransport-claim-recovery'/asset;folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    try:
        with (state/'source-recovery.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with sqlite3.connect(q.path.as_uri()+'?mode=ro',uri=True) as db:
                db.row_factory=sqlite3.Row
                claim=dict(db.execute('SELECT * FROM temporal_claims WHERE asset=?',(asset,)).fetchone())
                started=db.execute('SELECT started FROM temporal_attempts WHERE attempt=?',(claim['attempt'],)).fetchone()[0]
                stages=[dict(r) for r in db.execute('SELECT * FROM temporal_stages WHERE asset=?',(asset,))]
                if len(stages)!=1 or stages[0]['stage']!='source' or stages[0]['source_version']!=claim['source_version']:raise ValueError('source_only_stage_required')
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='temporal_chunk_attempts'").fetchone():
                    if any(json.loads(r[0])['parent_claim']['attempt']==claim['attempt'] for r in db.execute('SELECT request FROM temporal_chunk_attempts')):raise ValueError('body_request_exists')
            archived=[];pins=[]
            for path in (state/'queue-preflight-archived.sqlite3',state/'relocation/queue.sqlite3'):
                with path.open('rb') as stream:pins.append(hashlib.file_digest(stream,'sha256').hexdigest())
                with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as db:
                    db.row_factory=sqlite3.Row;archived.append([dict(r) for r in db.execute('SELECT * FROM temporal_claims WHERE asset=?',(asset,))])
            validate_cutovers(claim,started,migration,closed,archived,pins)
            from cricket.chunk_parent import verify_checkpoint
            evidence=runtime/'evidence'/asset/hashlib.sha256(claim['source_version'].encode()).hexdigest()
            if evidence.exists():raise ValueError('retained_evidence_requires_import')
            parent_root=Path(owner.context['parent_root'])
            if any(json.loads(path.read_bytes()).get('asset')==asset for path in parent_root.glob('*/intent.json')):raise ValueError('native_parent_exists')
            for pattern in ('*/prepared.json','*/*/prepared.json','*/package/job/request.json','*/*/package/job/request.json'):
                for path in (runtime/'remote-dispatch').glob(pattern):
                    if asset.encode() in path.read_bytes() or claim['attempt'].encode() in path.read_bytes():raise ValueError('retained_remote_request_requires_reconciliation')
            pool=json.loads((runtime/'stage-feeder/preparation-pool.json').read_bytes()).get('jobs',{})
            if any(row.get('asset')==asset for row in pool.values()):raise ValueError('preparation_owner_exists')
            stage=stages[0];source,digest=verify_checkpoint(stage['reference'],stage['digest'],asset,claim['source_version'],json.loads(claim['source_version'])[2])
            with source.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest()!=digest:raise ValueError('retained_source_changed')
            owner.context['policy_check']()
            if owner.context['current_version'](asset)!=claim['source_version']:raise ValueError('source_version_changed')
            transport=Transport(Target.STILL_FAWN_HOST,Path(cfg['inventory']))
            _,raw=transport.execute(['/usr/bin/python3','-c',SOURCE,json.dumps({'boot':closed['source_boot_id'],'runtime':str(runtime),'attempt':claim['attempt']})],timeout=20)
            source_fence=json.loads(raw)
            cleanup={'schema':'closed-cutover-pretransport-cleanup-v1','observed':time.time(),'claim':claim,
                'all_reaped':True,'remaining_pids':[],'return_absent':True,'source_fence':source_fence,
                'migration_sha256':hashlib.sha256(migration_raw).hexdigest(),'relocation_sha256':hashlib.sha256(closedraw).hexdigest(),
                'archive_sha256':pins,'source_sha256':digest,'native_parent_absent':True,'remote_request_absent':True,'canonical_evidence_absent':True}
            path=folder/('proof-'+str(time.time_ns())+'.json');save(path,cleanup)
            if ((state/'provider-config.json').read_bytes()!=cfgraw or (state/'migration.json').read_bytes()!=migration_raw
                    or (state/'ACTIVE').read_bytes()!=active_raw
                    or (state/'relocation/source-closed.json').read_bytes()!=closedraw):raise ValueError('coordinator_binding_changed')
            applied=False
            if apply:
                with q.transaction() as db:
                    if db.execute("SELECT 1 FROM temporal_stages WHERE asset=? AND stage!='source' LIMIT 1",(asset,)).fetchone():raise ValueError('native_body_stage_appeared')
                    applied=release_exact(db,claim,cleanup)
            result={'observed':time.time(),'asset':asset,'state':'verified','apply':apply,'released':applied,'proof':str(path),'model_signals':0}
            save(folder/('applied.json' if apply else 'checked.json'),result);print(json.dumps(result),flush=True)
    finally:owner.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('asset',type=lambda value:str(uuid.UUID(value)));parser.add_argument('--apply',action='store_true');parser.add_argument('--on-host',action='store_true');args=parser.parse_args()
    if args.on_host:execute(args.asset,args.apply)
    else:
        from start_handoff import INSTALL,remote
        here=Path(__file__).parent;files={name:(here/name).read_text() for name in ('recover_pretransport_claim.py','recover_legacy_claims.py')};pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest();installed=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':files})
        launch=r'''import json,shlex,subprocess,sys
p=json.load(sys.stdin);mode='apply' if p['apply'] else 'check';unit='household-video-pretransport-'+p['pin'][:12]+'-'+mode;environment=subprocess.check_output(['systemctl','show','household-video-index.service','-p','Environment','--value'],text=True);paths=next(v for v in shlex.split(environment) if v.startswith('PYTHONPATH='))
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=TimeoutStopSec=infinity','/usr/bin/env',paths,'/usr/bin/python3',p['script'],p['asset'],'--on-host',*(['--apply'] if p['apply'] else [])],check=True);print(json.dumps({'unit':unit,'asset':p['asset'],'apply':p['apply'],'mac_required':False}))'''
        print(json.dumps(remote('pumped-piglet',launch,{'pin':pin,'script':installed['recover_pretransport_claim.py'],'asset':args.asset,'apply':args.apply})))
