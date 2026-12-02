"""Verify a published index revision and one restored, digest-bound frame."""
import json
from pathlib import Path
import subprocess
from start_handoff import remote

CODE=r'''import hashlib,importlib.util,json,pathlib,re,shlex,sqlite3,subprocess,sys,time
p=json.load(sys.stdin);folder=pathlib.Path(p['target']);inventory=json.loads((folder/'inventory.json').read_bytes());runtime=pathlib.Path(inventory['catalog']['runtime'])
command=subprocess.check_output(['systemctl','show','household-video-index','-p','ExecStart','--value'],text=True)
environment=shlex.split(subprocess.check_output(['systemctl','show','household-video-index','-p','Environment','--value'],text=True))
for value in environment:
 if value.startswith('PYTHONPATH='):sys.path[:0]=value.partition('=')[2].split(':')
script=pathlib.Path(re.search(r'(/[^ ;]+/indexer.py)',command).group(1));spec=importlib.util.spec_from_file_location('selected_indexer',script);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
owner,index=module.load_owner()
try:
 with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
  revision=index.head(db);rows=db.execute("SELECT event,asset,descriptor,descriptor_sha256 FROM temporal_index_outbox WHERE state='indexed'").fetchall()
  counts=dict(db.execute('SELECT state,count(*) FROM temporal_index_outbox GROUP BY state'))
 directory,receipt,proof,_=index.verify_revision(runtime,revision)
 archived={row['event'] for row in inventory['catalog']['rows']};assets={row['asset'] for row in receipt['completed']}
 row=next(row for row in rows if row[0] in archived and row[1] in assets)
 descriptor,pin,_=index.validate_descriptor(row[2])
 if pin!=row[3] or descriptor['event']!=row[0]:raise ValueError('restored_descriptor_pin')
 manifest=pathlib.Path(descriptor['item']['manifest']);evidence=json.loads(manifest.read_bytes());sample=evidence['payload']['samples'][0];frame=manifest.parent/sample['file']
 if not frame.resolve().is_relative_to(runtime) or hashlib.sha256(frame.read_bytes()).hexdigest()!=sample['sha256']:raise ValueError('restored_frame_pin')
 with sqlite3.connect((directory/'temporal.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
  partition=db.execute('SELECT count(*) FROM partitions WHERE asset=?',(row[1],)).fetchone()[0]
  observations=db.execute('SELECT count(*) FROM observations WHERE asset=?',(row[1],)).fetchone()[0]
 if partition!=1:raise ValueError('restored_partition_absent')
 out={'observed':time.time(),'revision':revision,'published_directory':str(directory),'current_alias_matches':(runtime/'projection-current').resolve()==directory,'outbox':counts,'restored_indexed':sum(r[0] in archived for r in rows),'sample_asset':row[1],'partition_rows':partition,'observation_rows':observations,'frame':str(frame),'frame_bytes':frame.stat().st_size,'frame_sha256':sample['sha256']}
finally:owner.close()
print(json.dumps(out))
'''
if __name__=='__main__':
    receipt=json.loads(Path('/private/tmp/video-historical-index-copy.json').read_bytes())
    try:result=remote('pumped-piglet',CODE,receipt)
    except subprocess.CalledProcessError as exc:
        Path('/private/tmp/video-restored-index-check-error.txt').write_text(exc.stderr)
        raise SystemExit(exc.stderr)
    Path('/private/tmp/video-restored-index-verified.json').write_text(json.dumps(result));print(json.dumps(result))
