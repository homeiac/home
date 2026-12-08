"""Compare matched production face-backfill windows and verify Fun-Bedbug saves."""
import argparse
import json
from pathlib import Path
import re

from compare_face_client_windows import snapshot
from query_video_example import remote

SAVED = r'''
import json,os,sys
sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
import psycopg
p=json.load(sys.stdin)
os.environ['PGSERVICEFILE']='/etc/photo-enrichment/pg_service.conf'
os.environ['PGPASSFILE']='/etc/photo-enrichment/pgpass'
with psycopg.connect(service='photo_pipeline',connect_timeout=8) as db:
    db.execute('SET TRANSACTION READ ONLY')
    db.execute("SET LOCAL statement_timeout='8s'")
    count=db.execute("""
        SELECT count(DISTINCT (r.asset,r.sample_id))
        FROM public.household_video_face_observer r
        JOIN household_video_index.partition_data c ON c.asset=r.asset AND c.source_version=r.source_sha256
        JOIN household_video_index.frame_data f ON f.asset=r.asset AND f.sample=r.sample_id
        WHERE r.bridge='fun-bedbug' AND r.complete AND r.observed>%s AND r.observed<=%s
    """,(p['start'],p['end'])).fetchone()[0]
print(json.dumps({'committed_fun_bedbug_frames':count}))
'''


def compare(paths: list[Path]) -> tuple[dict, dict, dict]:
    pids = [re.search(r'^MainPID=(\d+)$', json.loads(path.read_text())['service'], re.M)[1] for path in paths]
    if len(set(pids)) != 1 or pids[0] == '0':
        raise ValueError('dispatcher_pid_changed')
    a0, a1, b0, b1 = (snapshot(path) for path in paths)
    samples = (a0,a1,b0,b1)
    for key in ('scope_frames','client_slots'):
        if len({item[key] for item in samples}) != 1:
            raise ValueError('backfill_scope_or_slot_limit_changed')
    times = [row['observed_timestamp_seconds'] for row in samples]
    base, trial = times[1]-times[0], times[3]-times[2]
    if not (base >= 225 and trial >= 225 and times[1] < times[2] and .8 <= trial/base <= 1.2):
        raise ValueError('need_non_overlapping_matched_production_windows')
    before = (a1['saved_frames']-a0['saved_frames'])*60/base
    after = (b1['saved_frames']-b0['saved_frames'])*60/trial
    values = {'pid':int(pids[0]),'baseline_seconds':base,'trial_seconds':trial,
              'baseline_saved_per_minute':before,'trial_saved_per_minute':after,
              'gain_percent':100*(after/before-1) if before else None,
              'baseline_frames':int(a1['saved_frames']-a0['saved_frames']),
              'trial_frames':int(b1['saved_frames']-b0['saved_frames']),
              'trial_held_change':int(b1['held_frames']-b0['held_frames'])}
    return values, b0, b1


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot',nargs=4,type=Path)
    args = parser.parse_args()
    values,b0,b1 = compare(args.snapshot)
    values.update(remote('pumped-piglet',SAVED,{'start':b0['observed_timestamp_seconds'],
                                              'end':b1['observed_timestamp_seconds']}))
    values['speedup_verified'] = (values['baseline_saved_per_minute'] > 0
        and values['trial_saved_per_minute'] > values['baseline_saved_per_minute']
        and values['committed_fun_bedbug_frames'] > 0)
    print(json.dumps(values,indent=2))
    if not values['speedup_verified']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
