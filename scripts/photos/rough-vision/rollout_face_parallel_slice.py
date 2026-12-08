"""Trial or promote a second Daft batch without restarting the dispatcher."""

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
drop=pathlib.Path('/etc/systemd/system/household-face-available-clients-live.service.d/40-tail-parallel.conf')
if p['action'] in ('start','promote','finish'):
    if b'def batch_lanes(' in (release/'face_backfill.py').read_bytes():
        raise ValueError('dispatcher_already_schedules_parallel_batches')
    previous=json.loads(config.read_bytes()) if config.exists() else {}
    finishing=p['action']=='finish'
    promoting=p['action'] in ('promote','finish')
    layered=bool(previous and not previous.get('stopped'))
    if layered and not promoting:raise ValueError('parallel_trial_already_exists')
    original=target.read_bytes()
    if promoting:
        if finishing:
            if not (previous.get('promoted') and layered and drop.is_file()):
                raise ValueError('existing_promoted_parallel_rollout_required')
            if str(pathlib.Path(previous['original']).parent/'boot.py') not in drop.read_text():
                raise ValueError('unexpected_parallel_boot_hook')
        else:
            proof,trial=p['proof'],p['trial']
            if (previous.get('promoted') or previous.get('started')!=trial['started'] or
                previous.get('assets')!=trial['assets'] or proof['pid']!=pid or
                not proof['speedup_observed'] or proof['seconds_per_window']!=300 or
                not proof['pair_receipts']['extra_complete']):
                raise ValueError('verified_parallel_trial_required')
        if layered:
            if sha(target)!=previous['entry_sha256']:raise ValueError('unexpected_trial_entrypoint')
            original=pathlib.Path(previous['original']).read_bytes().split(b'\n',2)[2]
            if hashlib.sha256(original).hexdigest()!=previous['original_sha256']:
                raise ValueError('saved_face_bridge_shim_changed')
        call('systemctl','is-active','household-face-available-clients-live.service')
        if drop.exists() and not finishing:raise ValueError('parallel_boot_hook_already_exists')
    if b'runpy.run_path(' not in original or subprocess.run(['mountpoint','-q',str(target)]).returncode:
        raise ValueError('expected_running_face_bridge_shim')
    sys.path.insert(0,str(release))
    from source_inputs import database
    with database() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db.execute("SET LOCAL statement_timeout='16s'")
        db.execute("SET LOCAL work_mem='64MB'")
        db.execute('SET LOCAL enable_nestloop=off')
        rows=db.execute('''WITH verified AS MATERIALIZED (
            SELECT DISTINCT r.asset,r.sample_id FROM public.household_video_face_observer r
            JOIN household_video_index.partition_data p ON p.asset=r.asset AND p.source_version=r.source_sha256
            WHERE r.complete)
          SELECT f.asset,count(*) FILTER(WHERE v.sample_id IS NULL) AS pending
          FROM household_video_index.frame_data f LEFT JOIN verified v ON v.asset=f.asset AND v.sample_id=f.sample
          GROUP BY f.asset HAVING count(*) FILTER(WHERE v.sample_id IS NULL)>0 ORDER BY pending DESC''').fetchall()
        inventory=db.execute('''SELECT md5(string_agg(asset || ':' || source_version || ':' || payload_digest,
                                        ',' ORDER BY asset)) FROM household_video_index.partition_data''').fetchone()[0]
    settings=(pathlib.Path('/proc')/str(pid)/'environ').read_bytes().split(b'\0')
    slots=int(next((entry.split(b'=',1)[1] for entry in settings if entry.startswith(b'FACE_CLIENT_SLOTS=')),b'1'))
    extra_slots=slots-len(rows)
    if extra_slots<(1 if promoting else 2):raise ValueError('insufficient_existing_dispatch_slot_headroom')
    candidates=[str(asset) for asset,count in rows if count>=72 and
                (promoting or not (library/'held'/str(asset)).exists())][:(extra_slots if promoting else 2)]
    extra_by_asset={}
    if finishing:
        long_sources={str(asset):count for asset,count in rows if count>12}
        ready={asset:count for asset,count in long_sources.items() if not (library/'held'/asset).exists()}
        eligible=ready or long_sources
        for _ in range(extra_slots):
            usable=[asset for asset,count in eligible.items()
                    if count>12*(1+extra_by_asset.get(asset,0))]
            if not usable:break
            asset=max(usable,key=lambda key:eligible[key]/(1+extra_by_asset.get(key,0)))
            extra_by_asset[asset]=extra_by_asset.get(asset,0)+1
        candidates=list(extra_by_asset)
    if len(candidates)<(1 if promoting else 2):raise ValueError('available_long_sources_required')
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
    record={'assets':candidates,'started':started,'expires':None if promoting else started+1200,'pid':pid,
            'original':str(legacy),'original_sha256':hashlib.sha256(original).hexdigest(),
            'entry_sha256':sha(layer),'target':str(target),'promoted':promoting,
            'inventory_digest':inventory if promoting else None,'pending_videos':len(rows),'slots':slots,
            'extra_by_asset':extra_by_asset}
    run_config.write_text(json.dumps(record))
    if layered:
        call('umount',str(target))
    if sha(target)!=record['original_sha256']:raise ValueError('prior_face_entrypoint_changed')
    call('mount','--bind',str(layer),str(target))
    config.write_text(json.dumps(record));config.chmod(0o600)
    if promoting:
        boot=run/'boot.py'
        boot.write_text('import hashlib,pathlib,subprocess\n'
            f'target=pathlib.Path({str(target)!r})\n'
            'digest=hashlib.sha256(target.read_bytes()).hexdigest()\n'
            f'if digest!={record["entry_sha256"]!r}:\n'
            f'    if digest!={record["original_sha256"]!r}:raise ValueError("prior_face_entrypoint_changed")\n'
            f'    subprocess.run(["mount","--bind",{str(layer)!r},str(target)],check=True)\n')
        compile(boot.read_text(),str(boot),'exec')
        drop.parent.mkdir(mode=0o755,parents=True,exist_ok=True)
        next_drop=drop.with_suffix('.next')
        next_drop.write_text(f'[Service]\nExecStartPost=/usr/bin/python3 {boot}\n')
        next_drop.replace(drop)
        call('systemctl','daemon-reload')
        call('/usr/bin/python3',str(boot))
elif p['action']=='stop':
    record=json.loads(config.read_bytes())
    if str(target)!=record['target'] or sha(target)!=record['entry_sha256']:raise ValueError('unexpected_active_face_entrypoint')
    if record.get('promoted'):
        drop.unlink(missing_ok=True)
        call('systemctl','daemon-reload')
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
    parser.add_argument('action', choices=('start', 'promote', 'finish', 'status', 'stop'))
    parser.add_argument('--trial', type=Path)
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args()
    packet = {'action': args.action}
    if args.action in ('start', 'promote', 'finish'):
        packet['module'] = (Path(__file__).resolve().parents[1] /
                            'mmaction2-library' / 'face_parallel_slice.py').read_text()
    if args.action == 'promote':
        if args.trial is None or args.proof is None:
            parser.error('promotion requires the trial and verification receipts')
        packet.update(trial=json.loads(args.trial.read_bytes()), proof=json.loads(args.proof.read_bytes()))
    try:
        print(json.dumps(remote('pumped-piglet', RUN, packet), indent=2))
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.strip()[-1100:]) from None


if __name__ == '__main__':
    main()
