"""Requeue positively closed SQLite-busy source preparation; never release claims."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time

ROOT=Path('/var/lib/household-video/coordinator-v1')
STOPS={'OperationalError: database is locked',
       'RuntimeError: extent_failed: OperationalError: database is locked'}

def read(path):
    return json.loads(path.read_bytes())

def atomic(path,value):
    temporary=path.with_name(path.name+'.recovery-tmp')
    with temporary.open('w') as stream:
        json.dump(value,stream,sort_keys=True);stream.flush();os.fsync(stream.fileno())
    temporary.replace(path)

def eligible(job,receipt,config,claim,processes):
    """A historical failure string alone cannot grant a retry."""
    if job.get('state')!='withheld' or receipt.get('stop') not in STOPS:return False
    if (receipt.get('all_reaped') is not True or receipt.get('cleanup_errors')
        or receipt.get('supervisor_attempt')!=job['token']
        or receipt.get('reader_pid') is not None
        or receipt.get('metadata_pid') is not None
        or receipt.get('owner_channel_pid') is not None):return False
    if (config.get('supervisor_attempt')!=job['token']
        or config.get('preparation_single_asset')!=job['asset']
        or config.get('preparation_job_root')!=job['root']):return False
    if not claim or tuple(claim)!=(job['version'],'pending','released','released'):return False
    if type(job.get('pid')) is not int or job['pid']<=0:return False
    return not any(pid==job['pid'] or group==job['pid'] for pid,group in processes)

def process_rows():
    result=subprocess.run(['/bin/ps','-axo','pid=,pgid='],capture_output=True,text=True,check=True)
    rows=[tuple(map(int,line.split())) for line in result.stdout.splitlines()]
    if not rows or any(len(row)!=2 or row[0]<=0 or row[1]<0 for row in rows):raise ValueError('process_inventory')
    return rows

def candidates(runtime):
    root=runtime/'stage-feeder';pool=read(root/'preparation-pool.json');withheld=read(root/'withheld-source-versions.json');result=[]
    processes=process_rows()
    with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        for key,job in pool['jobs'].items():
            if job.get('state')!='withheld':continue
            folder=Path(job['root']);expected=root/'preparation-jobs'/key/job['token']
            if folder!=expected or folder.resolve()!=folder:raise ValueError('source_folder_scope')
            receipt=read(folder/'progress.json');config=read(folder/'config.json')
            claim=db.execute('SELECT j.source_version,j.state,c.state,a.state FROM jobs j JOIN temporal_claims c ON c.asset=j.asset JOIN temporal_attempts a ON a.attempt=c.attempt WHERE j.asset=?',(job['asset'],)).fetchone()
            entry=withheld.get(key,{})
            if entry.get('asset')!=job['asset'] or entry.get('source_version')!=job['version']:continue
            if key!=hashlib.sha256((job['asset']+job['version']).encode()).hexdigest():raise ValueError('source_key')
            if eligible(job,receipt,config,claim,processes):result.append(key)
    return pool,withheld,result

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--apply',action='store_true');args=parser.parse_args()
    cfg=read(ROOT/'provider-config.json');descriptor=read(Path(cfg['owner']['path']));ctx=read(Path(descriptor['config']));runtime=Path(ctx['runtime']);root=runtime/'stage-feeder'
    with (ROOT/'source-recovery.lock').open('a+') as owner:
        fcntl.flock(owner,fcntl.LOCK_EX|fcntl.LOCK_NB)
        pool,withheld,keys=candidates(runtime)
        busy=[j for j in pool['jobs'].values() if j.get('state') in ('running','cleanup_pending')]
        if not args.apply or not keys or busy:
            print(json.dumps({'eligible':len(keys),'active_or_cleanup_jobs':len(busy),'changed':False}));return
        unit='household-video-source.service'
        if subprocess.run(['systemctl','is-active','--quiet',unit]).returncode:raise RuntimeError('source_service_not_active')
        # Existing supervisor cooperatively finishes any raced extent; no child signals.
        subprocess.run(['systemctl','stop',unit],check=True)
        try:
            if subprocess.run(['systemctl','is-active','--quiet',unit]).returncode==0:raise RuntimeError('source_not_closed')
            with (root/'feeder.lock').open('a+') as fence:
                fcntl.flock(fence,fcntl.LOCK_EX|fcntl.LOCK_NB)
                pool,withheld,keys=candidates(runtime)
                if any(j.get('state') in ('running','cleanup_pending') for j in pool['jobs'].values()):raise RuntimeError('source_cleanup_pending')
                backup=ROOT/'source-recovery-receipts'/str(time.time_ns());backup.mkdir(parents=True,mode=0o700)
                for name in ('preparation-pool.json','withheld-source-versions.json'):(backup/name).write_bytes((root/name).read_bytes())
                for key in keys:
                    pool['jobs'][key].update(state='deferred',next_check=time.time(),recovery_basis='positive_closed_sqlite_busy',recovery_receipt=str(backup))
                    withheld.pop(key)
                # If interrupted between files, remaining withholding still prevents admission.
                atomic(root/'preparation-pool.json',pool);atomic(root/'withheld-source-versions.json',withheld)
                receipt={'observed':time.time(),'requeued':keys,'queue_mutated':False,'ledger_mutated':False,'original_failure_preserved':True}
                atomic(backup/'receipt.json',receipt);atomic(ROOT/'source-recovery-latest.json',receipt)
                print(json.dumps(receipt))
        finally:
            subprocess.run(['systemctl','start',unit],check=True)

if __name__=='__main__':main()
