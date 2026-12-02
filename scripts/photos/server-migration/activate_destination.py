"""Activate only a copied, positively closed source checkpoint on Piglet."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import time

S=Path('/var/lib/household-video/coordinator-v1')
BACKEND='pumped-piglet-vm105/cuda'
ERROR="'pumped-piglet/vm105' is not a valid Target"

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def save(path,value):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,sort_keys=True));temp.replace(path)

def dispatch_source(raw):
    """Reclaimed slots must not reopen a backend explicitly drained for storage."""
    old='budget = {b: free[b] + max(0, before[b] - after[b]) for b in free}'
    new="budget = {b: 0 if b in getattr(self, 'dispatch_disabled', []) else free[b] + max(0, before[b] - after[b]) for b in free}"
    if raw.count(old)!=1:raise ValueError('scheduler_source_drift')
    return raw.replace(old,new)

def relocate_dispatch(cfg):
    """New immutable controller imports; existing worker releases stay pinned."""
    release=cfg['dispatch_release'];old=Path(release['path'])
    originals={name:(old/name).read_bytes() for name in release['files']}
    for name,raw in originals.items():
        if hashlib.sha256(raw).hexdigest()!=release['files'][name]:raise ValueError('dispatch_source_pin')
    name='photo_geometry/chunk_schedule.py'
    originals[name]=dispatch_source(originals[name].decode()).encode()
    pins={name:hashlib.sha256(raw).hexdigest() for name,raw in originals.items()}
    identifier=hashlib.sha256(json.dumps(pins,sort_keys=True).encode()).hexdigest()
    target=S/'dispatch-releases'/identifier
    for name,raw in originals.items():
        path=target/name;path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists() and path.read_bytes()!=raw:raise ValueError('immutable_dispatch_changed')
        path.write_bytes(raw)
    cfg['dispatch_release']={'path':str(target),'files':pins}
    cfg['disabled_backends']=['still-fawn-host/cpu']
    cfg['backends']['still-fawn-host/cpu']['offered_increment']=0

def add_local_transport(cfg):
    release=cfg['dispatch_release'];old=Path(release['path'])
    files={name:(old/name).read_bytes() for name in release['files']}
    for name,raw in files.items():
        if hashlib.sha256(raw).hexdigest()!=release['files'][name]:raise ValueError('dispatch_source_pin')
    files['photo_geometry/local_transport.py']=Path(__file__).with_name('local_transport.py').read_bytes()
    name='photo_geometry/chunk_native_worker.py';raw=files[name].decode()
    before='from .remote_transport import Target, Transport\n'
    if raw.count(before)!=1:raise ValueError('native_worker_source_drift')
    files[name]=raw.replace(before,before+'from .local_transport import configure\nconfigure(Transport, Target)\n').encode()
    pins={name:hashlib.sha256(raw).hexdigest() for name,raw in files.items()}
    target=S/'dispatch-releases'/hashlib.sha256(json.dumps(pins,sort_keys=True).encode()).hexdigest()
    for name,raw in files.items():
        path=target/name;path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists() and path.read_bytes()!=raw:raise ValueError('immutable_dispatch_changed')
        path.write_bytes(raw)
    cfg['dispatch_release']={'path':str(target),'files':pins}
    cfg['backend_releases'][BACKEND]=cfg['dispatch_release']

def retire_pretransport_failures(root, proof):
    """Only retry Piglet Target-constructor failures, retaining all old evidence."""
    receipt=S/'relocation/pretransport-retirement.json'
    retired=json.loads(receipt.read_bytes())['retired'] if receipt.exists() else []
    archive=root/'pretransport-failures';archive.mkdir(exist_ok=True)
    schedule=root/'schedule/scheduler.json';state=json.loads(schedule.read_bytes())
    for path in list((root/'operations').glob('*/operation.json')):
        v=json.loads(path.read_bytes());op=v['operation'];err=path.parent/'operation-error.json'
        if not err.exists():continue
        error=json.loads(err.read_bytes())
        if error.get('type')!='ValueError' or error.get('reason')!=ERROR:continue
        if op.get('operation')!='cache' or op.get('runtime',{}).get('backend')!=BACKEND:
            raise ValueError('unexpected_pretransport_failure')
        if (path.parent/'result.json').exists() or (path.parent/'cache-control').exists():
            raise ValueError('pretransport_side_effect_evidence')
        for invocation in v['invocations']:
            exit_path=path.parent/'fleet-control/children'/invocation['id']/'exit.json'
            if proof['exit_receipts'].get(str(exit_path))!=sha(exit_path):
                raise ValueError('source_exit_receipt_changed')
        enrollment=op['enrollment']['enrollment_id']
        parents=[p for p in state['parents'] if p['enrollment_id']==enrollment]
        if len(parents)!=1:raise ValueError('cache_parent_binding')
        cache=parents[0]['caches'].get(BACKEND,{})
        if cache.get('ready'):raise ValueError('failed_cache_already_ready')
        target=archive/path.parent.name
        if target.exists():raise ValueError('retirement_archive_collision')
        path.parent.rename(target)
        parents[0]['caches'].pop(BACKEND,None)
        retired.append({'operation':path.parent.name,'enrollment':enrollment,'archive':str(target)})
    if retired:
        save(S/'relocation/schedule-before-retirement.json',json.loads(schedule.read_bytes()))
        save(schedule,state)
    save(S/'relocation/pretransport-retirement.json',{'observed':time.time(),'retired':retired,'claim_changes':0})
    return retired

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--controller',type=Path,required=True);args=parser.parse_args()
    proof_path=S/'relocation/source-closed.json';proof=json.loads(proof_path.read_bytes())
    if proof.get('old_writers_reaped') is not True or proof['destination']!='pumped-piglet.maas':
        raise ValueError('source_closure_required')
    if os.uname().nodename!='pumped-piglet':raise ValueError('wrong_destination_host')
    cfgpath=S/'provider-config.json';cfg=json.loads(cfgpath.read_bytes());runtime=Path(proof['runtime'])
    if sha(cfgpath)!=proof['config_sha256']:
        original_path=S/'relocation/provider-config-before.json'
        if sha(original_path)!=proof['config_sha256']:raise ValueError('original_config_changed')
        original=json.loads(original_path.read_bytes())
        comparison=json.loads(json.dumps(cfg));comparison['dispatch_release']=original['dispatch_release']
        comparison['policy'].pop('disabled_backends',None);comparison.pop('disabled_backends',None)
        comparison['backends']['still-fawn-host/cpu']['offered_increment']=original['backends']['still-fawn-host/cpu']['offered_increment']
        if comparison!=original:raise ValueError('unexpected_preflight_config_change')
        cfg=original
    for unit in ('chunks','adopter','mac-dispatch','source','index'):
        value=subprocess.check_output(['systemctl','show','household-video-'+unit+'.service','-p','MainPID','--value'],text=True).strip()
        if value!='0':raise ValueError('destination_writer_already_active')
    db_source=S/'relocation/queue.sqlite3';db=runtime/'queue.sqlite3'
    if sha(db_source)!=proof['queue_sha256']:raise ValueError('queue_snapshot_changed')
    if db.exists() and sha(db)!=proof['queue_sha256']:raise ValueError('destination_queue_changed')
    shutil.copy2(db_source,db)
    with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as conn:
        if conn.execute('PRAGMA quick_check').fetchone()!=('ok',):raise ValueError('queue_integrity')
        if dict(conn.execute('SELECT state,count(*) FROM jobs GROUP BY state'))!=proof['jobs']:raise ValueError('queue_counts')
    retired=retire_pretransport_failures(Path(cfg['root']),proof)
    save(S/'relocation/provider-config-before.json',cfg)
    relocate_dispatch(cfg);add_local_transport(cfg);save(cfgpath,cfg)
    pin=sha(args.controller);selected=S/'controller-releases'/pin/'controller.py'
    selected.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(args.controller,selected)
    units=S/'relocation/units'
    for file in units.glob('*.service'):
        text=file.read_text()
        if file.name=='household-video-chunks.service':
            old=str(S/'controller.py')
            if text.count(old)!=1:raise ValueError('controller_unit_binding')
            text=text.replace(old,str(selected))
        (Path('/etc/systemd/system')/file.name).write_text(text)
    for file in units.glob('*.timer'):shutil.copy2(file,Path('/etc/systemd/system')/file.name)
    subprocess.run(['systemctl','daemon-reload'],check=True)
    # Check actual imports and fresh native access before enabling any writer.
    env={**os.environ,'PYTHONPATH':'/var/tmp/photo-geometry-20261129-v1/bundle/site','PYTHONDONTWRITEBYTECODE':'1'}
    result=subprocess.run(['/usr/bin/python3',str(selected),'--config',str(cfgpath),'--check'],env=env,capture_output=True,text=True)
    (S/'relocation/controller-preflight.log').write_text(result.stdout+result.stderr)
    if result.returncode:raise RuntimeError('destination_preflight_failed')
    save(S/'RELOCATED_ACTIVE',{'observed':time.time(),'source_proof_sha256':sha(proof_path),'controller_sha256':pin})
    names=['household-video-'+name+'.service' for name in ('chunks','adopter','mac-dispatch','source','index')]
    subprocess.run(['systemctl','enable',*names],check=True)
    subprocess.run(['systemctl','start',*names],check=True)
    save(S/'relocation/activated.json',{'observed':time.time(),'services':names,'controller_sha256':pin,
                                     'retired_pretransport_operations':len(retired),'jobs_at_handoff':proof['jobs']})

if __name__=='__main__':main()
