"""Reclaim retired Mac media duplicates only after size and SHA-256 comparison."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shlex
import subprocess
import time

from start_handoff import ssh

RUNTIME = (Path.home()/'Library/Application Support/photo-memory-acceptance/cricket-discovery'
           /'2026-11-30/temporal-runtime-001')
PAYLOAD_SUFFIXES = frozenset((
    '.jpg', '.jpeg', '.png', '.webp', '.mp4', '.mov', '.npz', '.npy', '.bin',
    '.tar', '.tgz', '.zip', '.whl',
))
ORIGINAL_STAGING_NAME = 'source.original'
GROUPS = ('evidence', 'remote-adopter', 'remote-dispatch', 'independent-chunks')
READ = r'''
import hashlib,json,os,pathlib,sys
packet=json.load(sys.stdin)
root=pathlib.Path(packet['root'])
if not pathlib.Path('/var/lib/household-video/coordinator-v1/RELOCATED_ACTIVE').is_file():
    raise ValueError('piglet_relocation_not_active')
if root.is_symlink() or not root.is_dir():
    raise ValueError('relocated_runtime_missing')
if packet.get('inventory'):
    group=root/packet['inventory']
    if group.is_symlink() or not group.resolve().is_relative_to(root):
        raise ValueError('inventory_group_outside_runtime')
    selected=[]
    size=0
    for parent,dirs,names in os.walk(group):
        dirs[:]=sorted(d for d in dirs if not (pathlib.Path(parent)/d).is_symlink())
        for name in sorted(names):
            path=pathlib.Path(parent)/name
            if ((path.suffix.lower() not in packet['suffixes'] and
                 path.name != packet.get('staging_name')) or path.is_symlink()):
                continue
            stat=path.stat()
            if stat.st_size < packet['minimum'] or stat.st_mtime>=packet['before']:
                continue
            selected.append([path.relative_to(root).as_posix(),stat.st_size])
            size+=stat.st_size
            if size>=packet['limit'] or len(selected)>=12000:
                print(json.dumps(selected));sys.exit(0)
    print(json.dumps(selected));sys.exit(0)
results={}
for row in packet['files']:
    path=root/row['path']
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root):
        continue
    with path.open('rb') as stream:
        before=path.stat()
        if before.st_size!=row['size']:
            continue
        actual=hashlib.file_digest(stream,'sha256').hexdigest()
        after=path.stat()
    if (before.st_size,before.st_mtime_ns,before.st_ino)==(after.st_size,after.st_mtime_ns,after.st_ino):
        results[row['path']]=actual
print(json.dumps(results))
'''


def identity(path: Path) -> dict:
    stat = path.lstat()
    allocated = stat.st_blocks * 512 if stat.st_nlink == 1 else 0
    return {'size':stat.st_size,'bytes':allocated,'inode':stat.st_ino,
            'mtime_ns':stat.st_mtime_ns,'ctime_ns':stat.st_ctime_ns}


def digest(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def manifest(group: str, limit: int, *, server_first: bool, minimum: int) -> list[dict]:
    marker = json.loads((RUNTIME/'MOVED_TO_SERVER.json').read_bytes())
    if marker['host']!='still-fawn' or marker['path']!=str(RUNTIME):
        raise ValueError('mac_relocation_marker_changed')
    before = min(marker['observed'],time.time()-86400)*1_000_000_000
    files = []
    if server_first:
        candidates = server_query({'inventory':group,'suffixes':sorted(PAYLOAD_SUFFIXES),
                                   'staging_name':ORIGINAL_STAGING_NAME if group == 'remote-dispatch' else None,
                                   'minimum':minimum,'limit':limit,'before':before/1_000_000_000})
        for name, size in candidates:
            path = RUNTIME/PurePosixPath(name)
            if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(RUNTIME.resolve()):
                continue
            item = identity(path)
            if item['size']==size and item['bytes'] and item['mtime_ns'] < before:
                files.append({'path':name,**item})
        return files
    size = 0
    for parent, dirs, names in os.walk(RUNTIME/group):
        dirs[:] = sorted(directory for directory in dirs if not (Path(parent)/directory).is_symlink())
        for name in sorted(names):
            path = Path(parent)/name
            staged_original = group == 'remote-dispatch' and path.name == ORIGINAL_STAGING_NAME
            if (path.suffix.lower() not in PAYLOAD_SUFFIXES and not staged_original) or path.is_symlink():
                continue
            item = identity(path)
            if not item['bytes'] or item['size'] < minimum or item['mtime_ns'] >= before:
                continue
            item['path'] = path.relative_to(RUNTIME).as_posix()
            files.append(item)
            size+=item['bytes']
            if size>=limit or len(files)>=3000:
                return files
    return files


def server_query(packet: dict):
    command = ssh('pumped-piglet')+[shlex.join(['/usr/bin/python3','-c',READ])]
    result = subprocess.run(command,input=json.dumps({'root':str(RUNTIME),**packet}),
                            text=True,capture_output=True,timeout=60)
    if result.returncode:
        raise RuntimeError((result.stderr or 'durable_copy_check_failed')[-650:])
    return json.loads(result.stdout)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group', choices=GROUPS, required=True)
    parser.add_argument('--limit-mib', type=int, default=512)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--server-first', action='store_true', help='Start with payloads present in the server copy')
    parser.add_argument('--minimum-kib', type=int, default=0)
    args = parser.parse_args()
    if args.limit_mib < 1:
        parser.error('limit must be positive')
    if args.minimum_kib < 0:
        parser.error('minimum must be non-negative')
    os.umask(0o077)
    files = manifest(args.group,args.limit_mib*1024*1024,
                     server_first=args.server_first,minimum=args.minimum_kib*1024)
    stats = {'checked_files':len(files),'verified_files':0,'verified_allocated_bytes':0,
             'reclaimed_allocated_bytes':0}
    with args.receipt.open('x') as receipt:
        for start in range(0,len(files),128):
            batch = files[start:start+128]
            matched = server_query({'files':batch})
            for item in batch:
                name = item['path']
                if name not in matched:
                    continue
                path = RUNTIME/PurePosixPath(name)
                metadata = {k:v for k,v in item.items() if k!='path'}
                try:
                    unchanged = (
                        path.resolve().is_relative_to(RUNTIME.resolve())
                        and identity(path) == metadata
                        and digest(path) == matched[name]
                        and identity(path) == metadata
                    )
                except FileNotFoundError:
                    continue
                if not unchanged:
                    continue
                stats['verified_files']+=1
                stats['verified_allocated_bytes']+=item['bytes']
                if args.apply:
                    path.unlink()
                    stats['reclaimed_allocated_bytes']+=item['bytes']
                receipt.write(json.dumps({'path':name,'sha256':matched[name],'bytes':item['bytes'],
                                          'removed':args.apply})+'\n')
                receipt.flush()
    print(json.dumps(stats,indent=2))


if __name__ == '__main__':
    main()
