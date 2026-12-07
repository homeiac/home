"""Compare matched windows of committed, source-current face-backfill frames."""

import argparse
import json
from pathlib import Path
import subprocess

from query_video_example import remote


READ = r"""
import json, os, pathlib, socket, subprocess, sys, time
sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
import psycopg
p=json.load(sys.stdin)
cutover=p['trial']['switched']
seconds=p['seconds']
warmup=p['warmup']
windows={'before':(cutover-seconds,cutover),'after':(cutover+warmup,cutover+warmup+seconds)}
if time.time()<windows['after'][1]+30:
    print(json.dumps({'ready':False,'seconds_until_ready':int(windows['after'][1]+30-time.time())+1}));sys.exit(0)
pid=int(subprocess.check_output(['systemctl','show','household-video-face-backfill.service','-p','MainPID','--value']))
if pid!=p['trial']['pid']:
    raise ValueError('dispatcher_pid_changed')
path=pathlib.Path('/run/household-face-bridge-fleet/dispatch.sock')
if path.stat().st_ctime!=cutover:
    raise ValueError('trial_route_changed')
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
    client.settimeout(3)
    client.connect(str(path))
    client.sendall(b'{"ping":true}\n')
    state=json.loads(client.makefile('rb').readline(8192))
admission=state.get('recognition_admission',{})
if not admission.get('available') or not admission.get('deferred'):
    raise ValueError('no_observed_recognition_admission')
os.environ['PGSERVICEFILE']='/etc/photo-enrichment/pg_service.conf'
os.environ['PGPASSFILE']='/etc/photo-enrichment/pgpass'
with psycopg.connect(service='photo_pipeline',connect_timeout=8) as db:
    db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
    db.execute("SET LOCAL statement_timeout='12s'")
    counts={}
    for name,(start,end) in windows.items():
        counts[name]=db.execute('''
            SELECT count(DISTINCT (r.asset,r.sample_id)),
                   count(DISTINCT (r.asset,r.sample_id)) FILTER (WHERE r.upload_created)
            FROM public.household_video_face_observer r
            JOIN household_video_index.partition_data c ON c.asset=r.asset AND c.source_version=r.source_sha256
            JOIN household_video_index.frame_data f ON f.asset=r.asset AND f.sample=r.sample_id
            WHERE r.complete AND r.observed>%s AND r.observed<=%s
        ''',(start,end)).fetchone()
before=counts['before'][0]*60/seconds
after=counts['after'][0]*60/seconds
print(json.dumps({'ready':True,'pid':pid,'switched':cutover,'seconds':seconds,'warmup':warmup,'windows':windows,
    'recognition_admission':admission,
    'complete_frames':{k:v[0] for k,v in counts.items()},'new_uploads':{k:v[1] for k,v in counts.items()},
    'before_saved_per_minute':before,'after_saved_per_minute':after,
    'increase_percent':(after/before-1)*100 if before else None,
    'improved':bool(before and after>before)}))
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trial', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=360)
    parser.add_argument('--warmup', type=int, default=120)
    args = parser.parse_args()
    if args.seconds < 240 or args.warmup < 60:
        parser.error('use at least 240 seconds of observation and 60 seconds of warmup')
    trial = json.loads(args.trial.read_bytes())
    if not trial.get('fallback') or not trial['broker'].get('recognition_admission', {}).get('available'):
        parser.error('an active recognition-admission trial receipt is required')
    try:
        proof = remote('pumped-piglet', READ, {'trial': trial, 'seconds': args.seconds,
                                               'warmup': args.warmup})
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.strip()[-900:]) from None
    print(json.dumps(proof, indent=2))


if __name__ == '__main__':
    main()
