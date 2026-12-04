"""Recover exact retained custody through the installed native acceptance contract.

Preparation is additive. Commit uses the existing completed claim and native
writer; it never resets claims or pretends that historical work ran again.
"""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys
import tarfile
import tempfile
import time

STATE = Path('/var/lib/household-video/coordinator-v1')


def sha(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def seal(path: Path, data: bytes) -> None:
    """Install only absent or byte-identical data, then fsync file and directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != data:
            raise ValueError('existing_custody_conflict:'+str(path))
    else:
        descriptor, temporary = tempfile.mkstemp(prefix='.'+path.name+'.',suffix='.partial',dir=path.parent)
        try:
            with os.fdopen(descriptor,'wb') as stream:
                stream.write(data); stream.flush(); os.fsync(stream.fileno())
            try:
                os.link(temporary,path)
            except FileExistsError:
                if path.is_symlink() or path.read_bytes()!=data:
                    raise ValueError('existing_custody_conflict:'+str(path)) from None
        finally:
            Path(temporary).unlink(missing_ok=True)
    with path.open('rb') as stream:
        os.fsync(stream.fileno())
    descriptor = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def save(path: Path, value: dict) -> None:
    seal(path, json.dumps(value, sort_keys=True, allow_nan=False).encode())


def native_check(packet: dict) -> dict:
    """Check the exact current completed claim, stage and positive reap proof."""
    runtime = Path(json.loads((STATE/'relocation/source-closed.json').read_bytes())['runtime'])
    if str(runtime) != packet['runtime']:
        raise ValueError('native_runtime_changed')
    with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row; db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
        job = dict(db.execute('SELECT * FROM jobs WHERE asset=?', (packet['asset'],)).fetchone())
        claim = dict(db.execute('SELECT * FROM temporal_claims WHERE asset=?', (packet['asset'],)).fetchone())
        attempt = dict(db.execute('SELECT * FROM temporal_attempts WHERE attempt=?', (claim['attempt'],)).fetchone())
        stages = [dict(r) for r in db.execute("SELECT * FROM temporal_stages WHERE asset=? AND source_version=? AND stage='joints'",
                                            (packet['asset'], packet['source_version']))]
    if job['state'] != 'complete' or job['source_version'] != packet['source_version'] or job['evidence_manifest'] != packet['item']['manifest']:
        raise ValueError('legacy_current_job_changed')
    if claim != packet['claim'] or claim['state'] != 'completed':
        raise ValueError('legacy_claim_changed')
    cleanup = json.loads(attempt['cleanup_json'] or '{}')
    if attempt['state'] != 'released' or cleanup.get('all_reaped') is not True or cleanup.get('remaining_pids') != []:
        raise ValueError('legacy_cleanup_unverified')
    selected = [s for s in stages if s['reference'] == packet['item']['manifest']]
    if len(selected) != 1 or selected[0] != packet['stage']:
        raise ValueError('legacy_stage_changed')
    if job.get('source_content_sha256') and job['source_content_sha256'] != packet['item']['source_sha256']:
        raise ValueError('legacy_source_changed')
    return {'job':job, 'claim':claim, 'attempt':attempt, 'stage':selected[0]}


def installed_owner():
    """Load the selected native writer rather than a copied or alternate authority."""
    # The configured unit is the source of the installed immutable index bundle.
    import subprocess
    unit = subprocess.check_output(['systemctl','show','household-video-index','-p','ExecStart','--value'], text=True)
    import re
    match = re.search(r'(\S+)/postgres_indexer.py', unit)
    if not match:
        raise ValueError('selected_postgres_indexer_not_found')
    import shlex
    environment = subprocess.check_output(['systemctl','show','household-video-index','-p','Environment','--value'], text=True)
    for entry in shlex.split(environment):
        name, _, value = entry.partition('=')
        if name in ('VIDEO_INDEX_LIBRARY','VIDEO_PG_CLIENT_SITE'):
            os.environ[name] = value
        elif name == 'PYTHONPATH':
            sys.path.extend(value.split(':'))
    code = Path(match[1]); sys.path.insert(0, str(code))
    import postgres_indexer
    legacy, owner, native, runtime = postgres_indexer.selected()
    path = Path(os.environ['VIDEO_INDEX_LIBRARY'])/'cricket/source_acceptance.py'
    spec = importlib.util.spec_from_file_location('cricket._legacy_recovery_acceptance', path)
    acceptance = importlib.util.module_from_spec(spec); spec.loader.exec_module(acceptance)
    from cricket.temporal_queue import Claim, Queue
    return owner, native, runtime, acceptance.prepare, acceptance.commit, native.build, Claim, Queue


def main(root: Path, commit_requested: bool = False) -> None:
    lock=(root/'recovery.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    packet = json.loads((root/'packet.json').read_bytes())
    before = native_check(packet)
    if sha(root/'custody.tar') != packet['archive_sha256']:
        raise ValueError('custody_archive_changed')
    source_root = Path(packet['item']['manifest']).parent.parent.resolve()
    attempt_root = Path(packet['attempt_root']).resolve()
    expected_root = Path(packet['runtime'])/'evidence'/packet['asset']/hashlib.sha256(packet['source_version'].encode()).hexdigest()
    if source_root != expected_root or attempt_root.name != packet['claim']['attempt'] or not attempt_root.is_relative_to(Path(packet['runtime'])/'consumer-service'):
        raise ValueError('legacy_path_scope')
    with tarfile.open(root/'custody.tar', 'r:') as archive:
        members = archive.getmembers()
        if {m.name for m in members} != set(packet['files']) or len(members) != len(packet['files']):
            raise ValueError('custody_archive_inventory')
        for member in members:
            info = packet['files'][member.name]; destination = Path(info['path'])
            if not member.isfile() or not destination.is_absolute() or destination.resolve()!=destination or not any(destination.is_relative_to(p) for p in (source_root,attempt_root)):
                raise ValueError('custody_member_scope')
            raw = archive.extractfile(member).read()
            if hashlib.sha256(raw).hexdigest() != info['sha256']:
                raise ValueError('custody_member_digest')
            seal(destination, raw)
    if sha(Path(packet['item']['manifest'])) != packet['stage']['digest']:
        raise ValueError('restored_manifest_digest')
    native_check(packet)
    owner,native,runtime,prepare,commit,build,Claim,Queue = installed_owner()
    if runtime != Path(packet['runtime']) or owner.context['current_version'](packet['asset']) != packet['source_version']:
        raise ValueError('current_source_access_changed')
    claim = Claim(**{k:v for k,v in packet['claim'].items() if k!='state'})
    # This is a fresh recovery audit, not a retroactive claim about the old GPU/CPU.
    origin = {'schema':'temporal-execution-origin-v1','asset':packet['asset'],'source_version':packet['source_version'],
              'stage':'joints','profile':packet['stage']['profile'],'output_reference':packet['item']['manifest'],
              'output_sha256':packet['stage']['digest'],'execution_backend':'unknown_legacy',
              'evidence':{'basis':'original_retained_completion_and_current_native_binding',
                          'original_execution_backend_verified':False,'new_inference':False,
                          'packet_sha256':sha(root/'packet.json'),'archive_sha256':packet['archive_sha256'],
                          'receipt_pins':{v['path']:v['sha256'] for v in packet['files'].values() if Path(v['path']).is_relative_to(attempt_root)}}}
    save(root/'execution-origin.json', origin)
    descriptor = prepare(root, claim, packet['stage']['profile'], packet['item'], root/'execution-origin.json', build)
    d,pin,_ = native.validate_descriptor(descriptor)
    qualification = {'descriptor':str(descriptor),'descriptor_sha256':pin,'event':d['event'],
                     'asset':packet['asset'],'retained_files':len(packet['files']),'new_inference':False}
    save(root/'qualified.json', qualification)
    if not commit_requested:
        print(json.dumps(qualification)); return
    # Backup only this source's current authority before the existing native CAS.
    save(root/'native-before.json', before)
    native_check(packet)
    result = commit(Queue(runtime/'queue.sqlite3'), claim, descriptor, owner.context['current_version'])
    if result['new_native_completion'] or result['accepted_at']!=before['job']['access_observed']:
        raise ValueError('legacy_acceptance_time_or_completion_changed')
    after=native_check(packet)
    if before['claim']!=after['claim'] or before['job']['access_observed']!=after['job']['access_observed']:
        raise ValueError('legacy_authority_changed_after_commit')
    with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        native.native_event(db,result['event'])
    save(root/'acceptance-result.json',result)
    print(json.dumps(result))


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('root',type=Path);parser.add_argument('--commit',action='store_true')
    args=parser.parse_args();main(args.root,args.commit)
