"""Stage one exact Mac-retained legacy source for server-owned qualification.

No native acceptance is committed here. Original manifests and JPEGs are copied
without overwriting any different existing file, and no model runs are launched.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote, ssh
from inspect_native_outbox import READ
from recover_legacy import sha

INSTALL = r'''import hashlib,json,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/custody')/p['key'];root.mkdir(parents=True,exist_ok=True)
for name,data in [('recover_legacy.py',p['code']),('packet.json',json.dumps(p['packet'],sort_keys=True,allow_nan=False))]:
 f=root/name
 if f.exists() and f.read_text()!=data:raise ValueError('immutable_recovery_changed')
 if not f.exists():f.write_text(data)
print(json.dumps({'root':str(root),'code_sha256':hashlib.sha256(p['code'].encode()).hexdigest()}))'''

TRANSFER = r'''import hashlib,os,pathlib,sys
root=pathlib.Path(sys.argv[1]);expected=sys.argv[2];target=root/'custody.tar'
if target.exists():
 if hashlib.file_digest(target.open('rb'),'sha256').hexdigest()!=expected:raise ValueError('existing_archive_changed')
 sys.stdin.buffer.read();print('reused');sys.exit(0)
partial=root/'custody.partial'
with partial.open('wb') as out:
 while chunk:=sys.stdin.buffer.read(1048576):out.write(chunk)
 out.flush();os.fsync(out.fileno())
if hashlib.file_digest(partial.open('rb'),'sha256').hexdigest()!=expected:raise ValueError('transfer_digest')
partial.rename(target);fd=os.open(root,os.O_DIRECTORY);os.fsync(fd);os.close(fd)
print('verified')'''

START = r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path(p['root']);unit='household-video-custody-'+root.name[:28]+'-'+str(time.time_ns())
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Nice=10','--property=StandardOutput=append:'+str(root/'qualification.log'),'--property=StandardError=append:'+str(root/'qualification.log'),'/usr/bin/python3',str(root/'recover_legacy.py'),str(root)],check=True)
print(json.dumps({'root':str(root),'unit':unit,'native_commit':False,'mac_required':False}))'''

READY = r'''import hashlib,json,os,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path(p['root'])
sys.path.insert(0,str(root));from recover_legacy import save,sha
value={'code_sha256':sha(root/'recover_legacy.py'),'packet_sha256':sha(root/'packet.json'),'archive_sha256':sha(root/'custody.tar')}
save(root/'ready.json',value)
print(json.dumps({'root':str(root),'ready':value,'native_commit':False,'mac_required_for_acceptance':False}))'''


def prepare(asset: str, attempt: Path) -> tuple[dict, Path]:
    record = remote('pumped-piglet', READ, {'asset': asset})
    if record['outbox']:
        raise ValueError('existing_acceptance_requires_replay_not_recovery')
    claim = record['claim'][0]
    if claim['state'] != 'completed' or attempt.name != claim['attempt']:
        raise ValueError('original_completed_claim_required')
    stages = [s for s in record['stages'] if s['stage']=='joints' and s['source_version']==claim['source_version']]
    if len(stages)!=1:raise ValueError('unique_joints_stage_required')
    stage=stages[0];manifest=Path(stage['reference']);envelope=json.loads(manifest.read_bytes())
    if sha(manifest)!=stage['digest']:raise ValueError('original_manifest_digest')
    original=json.loads((attempt/'receipt.json').read_bytes())
    results=[r for r in original['completed'] if r['asset']==asset]
    if original.get('all_reaped') is not True or len(results)!=1:raise ValueError('original_completion_receipt')
    result=results[0];item={'asset':asset,'source_sha256':result['source_sha256'],**result['joints']}
    if item['manifest']!=str(manifest) or item['source_sha256']!=envelope['payload']['source_sha256']:
        raise ValueError('original_receipt_binding')
    files={manifest,Path(item['actions']),attempt/'receipt.json'}
    existing=[r for r in record['execution'] if r['source_version']==claim['source_version'] and r['stage']=='joints' and r['profile']==stage['profile']]
    if len(existing)>1:raise ValueError('ambiguous_existing_execution')
    execution=existing[0] if existing else None
    if execution:
        if execution['output_reference']!=str(manifest) or execution['output_sha256']!=stage['digest']:
            raise ValueError('existing_execution_output_changed')
        origin=Path(execution['provenance_reference'])
        if origin.is_file() and sha(origin)==execution['provenance_sha256']:files.add(origin)
        elif record['execution_custody'].get(str(origin))!=execution['provenance_sha256']:
            raise ValueError('existing_execution_provenance_custody')
    for name in ('receipt.json','publication-intent.json','publication-committed.json','adoption-intent.json','job.json','plan.json','finalize.json'):
        if (attempt/name).is_file():files.add(attempt/name)
    for sample in envelope['payload']['samples']:
        path=(manifest.parent/sample['file']).resolve()
        if sha(path)!=sample['sha256']:raise ValueError('retained_frame_digest')
        files.add(path)
    root=Path('/private/tmp/mmaction2-evidence/legacy-custody')/(asset+'-'+stage['digest'][:12]);root.mkdir(parents=True,exist_ok=True)
    inventory={}
    archive=root/'custody.tar'
    with tarfile.open(archive,'w:') as out:
        for i,path in enumerate(sorted(files)):
            name=f'{i:08d}';inventory[name]={'path':str(path),'sha256':sha(path)}
            out.add(path,arcname=name,recursive=False)
    packet={'asset':asset,'runtime':record['runtime'],'source_version':claim['source_version'],'claim':claim,
            'stage':stage,'item':item,'attempt_root':str(attempt),'files':inventory,'archive_sha256':sha(archive),
            'existing_execution':execution}
    (root/'packet.json').write_text(json.dumps(packet,sort_keys=True))
    return packet,archive


def submit(packet: dict, archive: Path, inbox: bool = False) -> dict:
    """Ship data; only the server subsequently qualifies and accepts it."""
    code=Path(__file__).with_name('recover_legacy.py').read_text()
    key=packet['asset']+'-'+hashlib.sha256(code.encode()+json.dumps(packet,sort_keys=True).encode()).hexdigest()[:16]
    installed=remote('pumped-piglet',INSTALL,{'key':key,'code':code,'packet':packet})
    with archive.open('rb') as stream:
        subprocess.run(ssh('pumped-piglet')+[shlex.join(['/usr/bin/python3','-c',TRANSFER,installed['root'],packet['archive_sha256']])],stdin=stream,check=True,timeout=180,capture_output=True)
    started=remote('pumped-piglet',READY if inbox else START,installed)
    (archive.parent/'server.json').write_text(json.dumps(started,sort_keys=True))
    return {**started,'files':len(packet['files']),'bytes':archive.stat().st_size,'code_sha256':installed['code_sha256']}


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('asset');parser.add_argument('attempt',type=Path)
    parser.add_argument('--submit',action='store_true');parser.add_argument('--inbox',action='store_true');args=parser.parse_args()
    packet,archive=prepare(args.asset,args.attempt.resolve())
    if not args.submit:
        print(json.dumps({'packet':str(archive.parent/'packet.json'),'archive':str(archive),'files':len(packet['files']),'bytes':archive.stat().st_size}))
    else:
        print(json.dumps(submit(packet,archive,args.inbox)))
