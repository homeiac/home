"""Audit the deployed face job's storage footprint without writing to its files."""
import json
import subprocess

from query_video_example import remote

READ = r'''
import hashlib,json,pathlib,re,shutil,subprocess
unit=subprocess.check_output(['systemctl','show','household-video-face-backfill.service',
                              '-p','ExecStart','--value'],text=True)
match=re.search(r'/usr/bin/python3 (\S+)/face_backfill.py (\S+)',unit)
if not match:raise ValueError('unrecognized_face_worker')
release,library=map(pathlib.Path,match.groups())
root=library/'face-backfill'
files=('face_backfill.py','native_faces.py','source_inputs.py','face_recognition_jobs.py',
       'cricket/immich_frames.py','rollout_telemetry.py')
code={name:(release/name).read_bytes() for name in files}
operations=re.compile(rb'\b(?:pg_dump(?:all)?|pg_basebackup|pg_(?:backup_start|backup_stop|start_backup|stop_backup)|pg_create_restore_point|pg_switch_wal|vzdump|restic|borg)\b|\b(?:zfs|lvcreate|qm|pct|btrfs)\s+snapshot\b',re.I)
storage=shutil.disk_usage(root)
du=subprocess.check_output(['du','-k','-s',str(root)],text=True,timeout=15)
writes={
 'existing_frame_paths':b'stage_frames=False' in code['face_backfill.py'],
 'inventory_read_only':b'?mode=ro' in code['source_inputs.py'] and b'PRAGMA query_only=ON' in code['source_inputs.py'],
}
print(json.dumps({'release':release.name,'worker_state_kib':int(du.split()[0]),
   'worker_filesystem_free_bytes':storage.free,'worker_filesystem_total_bytes':storage.total,
   'relevant_source_sha256':{name:hashlib.sha256(raw).hexdigest() for name,raw in code.items()},
   'backup_operation_references':sorted(name for name,raw in code.items() if operations.search(raw)),
   **writes}))
'''

if __name__ == '__main__':
    try:
        print(json.dumps(remote('pumped-piglet', READ, {}),indent=2))
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'storage audit failed')[-1200:]) from None
