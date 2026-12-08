"""Compare committed production face frames with two and three detection slots."""

import argparse
import json
from pathlib import Path
import subprocess

from query_video_example import remote


MEASURE = r"""
import json, os, subprocess, sys, time

p=json.load(sys.stdin)
trial=p['trial']
cutover=trial['started']
start=cutover+60
end=trial['stoppedAdmitting']
seconds=int(end-start)
if seconds < 240:
    raise ValueError('Detection trial did not run long enough to measure')
end=start+seconds
unit='household-video-face-backfill.service'
fields=dict(line.split('=',1) for line in subprocess.check_output(
    ['systemctl','show',unit,'-p','MainPID,ActiveState,ExecMainStartTimestamp'],text=True).splitlines())
started=float(subprocess.check_output(['date','-d',fields['ExecMainStartTimestamp'],'+%s.%N'],text=True))
if fields['ActiveState']!='active' or started>=cutover-seconds:
    raise ValueError('Backfill dispatcher is no longer continuous across both windows')
if time.time()<end+15:
    print(json.dumps({'ready':False,'seconds_until_ready':int(end+15-time.time())+1}));sys.exit(0)

sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
import psycopg
os.environ['PGSERVICEFILE']='/etc/photo-enrichment/pg_service.conf'
os.environ['PGPASSFILE']='/etc/photo-enrichment/pgpass'
windows={'two_slots':(cutover-seconds,cutover),'three_slots':(start,end)}
with psycopg.connect(service='photo_pipeline',connect_timeout=8) as db:
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    db.execute("SET LOCAL statement_timeout='10s'")
    results={}
    for arm,(first,last) in windows.items():
        results[arm]=db.execute('''
            SELECT count(DISTINCT (r.asset,r.sample_id)),
                   count(DISTINCT (r.asset,r.sample_id)) FILTER (WHERE r.upload_created)
            FROM public.household_video_face_observer r
            JOIN household_video_index.partition_data c ON c.asset=r.asset AND c.source_version=r.source_sha256
            JOIN household_video_index.frame_data f ON f.asset=r.asset AND f.sample=r.sample_id
            WHERE r.complete AND r.observed>%s AND r.observed<=%s
        ''',(first,last)).fetchone()
rates={arm:counts[0]*60/seconds for arm,counts in results.items()}
print(json.dumps({'ready':True,'pid':int(fields['MainPID']),'seconds_per_arm':seconds,
                  'windows':windows,'frames':{arm:counts[0] for arm,counts in results.items()},
                  'fresh_uploads':{arm:counts[1] for arm,counts in results.items()},
                  'saved_frames_per_minute':rates,'trial':trial,
                  'improvement_percent':100*(rates['three_slots']/rates['two_slots']-1) if rates['two_slots'] else None}))
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('receipt', type=Path)
    args = parser.parse_args()
    records = (json.loads(line) for line in args.receipt.read_text().splitlines() if line.startswith('{'))
    trial = next((row for row in records if 'stoppedAdmitting' in row), None)
    if trial is None:
        raise SystemExit('The detection trial has not finished and drained')
    if trial['completed'] <= 0 or trial['peakActive'] != 3 or trial['samplesAtThree'] <= 0:
        raise SystemExit('The trial did not demonstrate three simultaneous detection jobs')
    try:
        proof = remote('pumped-piglet', MEASURE, {'trial': trial})
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.strip()[-900:]) from None
    print(json.dumps(proof, indent=2))


if __name__ == '__main__':
    main()
