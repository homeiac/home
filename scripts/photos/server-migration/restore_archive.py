"""Verify copied immutable evidence, then retry only its missing-file index holds."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time

def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def verify_files(inventory, progress=lambda count:None):
    root=Path(inventory['catalog']['runtime'])
    for count,(name,expected) in enumerate(inventory['files'].items(),1):
        path=Path(name)
        if not path.is_relative_to(root) or path.resolve()!=path:
            raise ValueError('archive_path_scope')
        before=path.stat()
        if before.st_size!=expected['bytes'] or file_hash(path)!=expected['sha256']:
            raise ValueError('archive_content_changed:'+name)
        after=path.stat()
        fields=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')
        if any(getattr(after,k)!=getattr(before,k) for k in fields):raise ValueError('archive_changed_during_verification')
        if count%1000==0:progress(count)

def retry_event(db,row):
    """CAS only the exact derived missing-file hold; never change acceptance."""
    current=db.execute('SELECT state,descriptor,descriptor_sha256 FROM temporal_index_outbox WHERE event=?',(row['event'],)).fetchone()
    hold=db.execute('SELECT reason FROM temporal_index_holds WHERE event=?',(row['event'],)).fetchone()
    if current!=('held',row['descriptor'],row['sha256']) or not hold or not hold[0].startswith('FileNotFoundError:'):
        return False
    db.execute("UPDATE temporal_index_outbox SET state='pending' WHERE event=? AND state='held' AND descriptor_sha256=?",(row['event'],row['sha256']))
    db.execute('DELETE FROM temporal_index_holds WHERE event=?',(row['event'],))
    db.execute('DELETE FROM temporal_index_retries WHERE event=?',(row['event'],))
    return True

def main(path,expected):
    if file_hash(path)!=expected:raise ValueError('archive_inventory_pin')
    inventory=json.loads(path.read_bytes());folder=path.parent
    if inventory['missing'] or inventory['invalid']:raise ValueError('archive_incomplete')
    def save(name,value):
        target=folder/name;tmp=target.with_suffix('.tmp')
        tmp.write_text(json.dumps({'observed':time.time(),**value}));tmp.replace(target)
    verify_files(inventory,lambda count:save('progress.json',{'phase':'verifying','files':count}))
    os.sync()
    command=subprocess.check_output(['systemctl','show','household-video-index','-p','ExecStart','--value'],text=True)
    script=Path(re.search(r'(/[^ ;]+/indexer.py)',command).group(1))
    spec=importlib.util.spec_from_file_location('selected_indexer',script)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    owner,index=module.load_owner();q=owner.context['queue'];requeued=[];failed=[]
    if q.path.parent!=Path(inventory['catalog']['runtime']):raise ValueError('archive_runtime_binding')
    try:
        for row in inventory['catalog']['rows']:
            try:
                descriptor,pin,_=index.validate_descriptor(row['descriptor'])
                if descriptor['event']!=row['event'] or pin!=row['sha256']:raise ValueError('archive_event_binding')
                with sqlite3.connect(q.path.as_uri()+'?mode=ro',uri=True) as db:
                    native=index.native_event(db,row['event'])
                if native[5:7]!=(row['descriptor'],pin):raise ValueError('archive_native_pin')
                # The live index owner performs fresh access/version checks before
                # indexing; restoring this queue entry does not grant access.
                with q.transaction() as db:
                    if index.native_event(db,row['event'])!=native:raise ValueError('archive_native_changed')
                    if retry_event(db,row):requeued.append(row['event'])
            except Exception as exc:
                failed.append({'event':row['event'],'reason':type(exc).__name__+':'+str(exc)})
            save('progress.json',{'phase':'restoring','requeued':len(requeued),'failed':len(failed)})
    finally:
        closure=owner.close()
    save('result.json',{'files_verified':len(inventory['files']),'bytes_verified':sum(x['bytes'] for x in inventory['files'].values()),
                       'requeued':requeued,'failed':failed,'metadata_cleanup':closure,'accepted_mutations':0,'model_runs':0})

if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2])
