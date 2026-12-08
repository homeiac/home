"""Trial a second Daft batch on two long sources without restarting the dispatcher."""

import argparse
import json
from pathlib import Path
import subprocess

from query_video_example import remote


RUN = r"""
import hashlib,json,os,pathlib,re,subprocess,sys,time
p=json.load(sys.stdin)
base=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library')
library=base/'library'/'face-backfill'
stage=base/'face-parallel-slice'
config=stage/'config.json'
def call(*args):return subprocess.check_output(args,text=True,timeout=12).strip()
unit='household-video-face-backfill.service'
pid=int(call('systemctl','show',unit,'-p','MainPID','--value'))
if not pid or call('systemctl','is-active',unit)!='active':raise ValueError('face_dispatcher_not_active')
if os.stat('/proc/self/ns/mnt').st_ino!=os.stat(f'/proc/{pid}/ns/mnt').st_ino:raise ValueError('mount_namespace_differs')
execution=call('systemctl','show',unit,'-p','ExecStart','--value')
release=pathlib.Path(re.search(r'/usr/bin/python3 (\S+)/face_backfill.py ',execution)[1])
target=release/'native_faces.py'
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
if p['action']=='start':
    if config.exists() and not json.loads(config.read_bytes()).get('stopped'):
        raise ValueError('parallel_trial_already_exists')
    original=target.read_bytes()
    if b'runpy.run_path(' not in original or subprocess.run(['mountpoint','-q',str(target)]).returncode:
        raise ValueError('expected_running_face_bridge_shim')
    sys.path.insert(0,str(release))
    from source_inputs import database
    with database() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db.execute("SET LOCAL statement_timeout='8s'")
        db.execute('SET LOCAL enable_nestloop=off')
        rows=db.execute('''WITH verified AS MATERIALIZED (
            SELECT DISTINCT r.asset,r.sample_id FROM public.household_video_face_observer r
            JOIN household_video_index.partition_data p ON p.asset=r.asset AND p.source_version=r.source_sha256
            WHERE r.complete)
          SELECT f.asset,count(*) FILTER(WHERE v.sample_id IS NULL) AS pending
          FROM household_video_index.frame_data f LEFT JOIN verified v ON v.asset=f.asset AND v.sample_id=f.sample
          GROUP BY f.asset HAVING count(*) FILTER(WHERE v.sample_id IS NULL)>0 ORDER BY pending DESC''').fetchall()
    candidates=[str(asset) for asset,count in rows if count>=72 and not (library/'held'/str(asset)).exists()][:2]
    if len(candidates)!=2:raise ValueError('two_available_long_sources_required')
    # The trial's two extra batches fit within 12 slots only for the observed tail.
    if len(rows)>10:raise ValueError('insufficient_existing_dispatch_slot_headroom')
    run=stage/str(time.time_ns())
    run.mkdir(mode=0o700,parents=True)
    legacy=run/'original.py'
    layer=run/'entry.py'
    component=run/'face_parallel_slice.py'
    run_config=run/'run.json'
    module=p['module'];compile(module,str(component),'exec')
    component.write_text(module)
    legacy.write_bytes(f'import sys\nsys.path.insert(0, {str(release)!r})\n'.encode()+original)
    layer.write_text(f'import json, sys\nfrom pathlib import Path\nsys.path.insert(0,{str(run)!r})\n'
                     f'from face_parallel_slice import run\nrun(Path(sys.argv[1]),json.loads(Path({str(run_config)!r}).read_bytes()))\n')
    started=time.time()
    record={'assets':candidates,'started':started,'expires':started+1200,'pid':pid,
            'original':str(legacy),'original_sha256':sha(target),'entry_sha256':sha(layer),'target':str(target)}
    run_config.write_text(json.dumps(record));config.write_text(json.dumps(record));config.chmod(0o600)
    try:call('mount','--bind',str(layer),str(target))
    except Exception:
        config.unlink(missing_ok=True);raise
elif p['action']=='stop':
    record=json.loads(config.read_bytes())
    if str(target)!=record['target'] or sha(target)!=record['entry_sha256']:raise ValueError('unexpected_active_face_entrypoint')
    call('umount',str(target))
    if sha(target)!=record['original_sha256']:raise ValueError('previous_native_entrypoint_changed')
    # Already admitted child processes have read the configuration and may finish.
    record['stopped']=time.time();config.write_text(json.dumps(record))
else:
    record=json.loads(config.read_bytes())
if int(call('systemctl','show',unit,'-p','MainPID','--value'))!=pid:raise ValueError('face_dispatcher_restarted')
print(json.dumps(record))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('start', 'status', 'stop'))
    args = parser.parse_args()
    packet = {'action': args.action}
    if args.action == 'start':
        packet['module'] = (Path(__file__).resolve().parents[1] /
                            'mmaction2-library' / 'face_parallel_slice.py').read_text()
    try:
        print(json.dumps(remote('pumped-piglet', RUN, packet), indent=2))
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.strip()[-1100:]) from None


if __name__ == '__main__':
    main()
