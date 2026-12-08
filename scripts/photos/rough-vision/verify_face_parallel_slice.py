"""Count committed source-current frames before and during the face-batch slice."""

import argparse
import json
from pathlib import Path
import subprocess

from query_video_example import remote


READ = r"""
import collections,json,os,pathlib,subprocess,sys,time
p=json.load(sys.stdin); now=time.time(); start=p['started']; seconds=p.get('seconds',300)
finish=start+60+seconds
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/library/face-backfill/runs')
paired=collections.Counter()
for asset in p['assets']:
 for path in (root/asset).glob('*/*/*/parallel-slice.json'):
  try: row=json.loads(path.read_bytes())
  except (OSError,ValueError):continue
  if start<=row['started']<=min(now,finish):
   paired['finished']+=1
   if row['sibling_complete']:paired['extra_complete']+=1
   else:paired['extra_pending_or_failed']+=1
   if row['primary_exit']:paired['primary_failed']+=1
pid=int(subprocess.check_output(['systemctl','show','household-video-face-backfill.service','-p','MainPID','--value']))
if pid!=p['pid']:raise ValueError('dispatcher_restarted')
if now<finish+15:
 print(json.dumps({'ready':False,'pair_receipts':paired,'seconds_until_ready':round(finish+15-now)}));sys.exit(0)
sys.path.insert(0,'/var/lib/household-video/coordinator-v1/pg-client/current')
import psycopg
os.environ['PGSERVICEFILE']='/etc/photo-enrichment/pg_service.conf'
os.environ['PGPASSFILE']='/etc/photo-enrichment/pgpass'
windows={'before':(start-seconds,start),'trial':(start+60,finish)}
counts={};outcomes={}
with psycopg.connect(service='photo_pipeline',connect_timeout=8) as db:
 db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
 db.execute("SET LOCAL statement_timeout='8s'")
 for name,(left,right) in windows.items():
  total,cohort=db.execute('''
   SELECT count(DISTINCT (r.asset,r.sample_id)),
     count(DISTINCT (r.asset,r.sample_id)) FILTER(WHERE r.asset=ANY(%s))
   FROM public.household_video_face_observer r
   JOIN household_video_index.partition_data p ON p.asset=r.asset AND p.source_version=r.source_sha256
   JOIN household_video_index.frame_data f ON f.asset=r.asset AND f.sample=r.sample_id
   WHERE r.complete AND r.observed>%s AND r.observed<=%s''',(p['assets'],left,right)).fetchone()
  counts[name]={'all_frames_per_minute':total*60/seconds,'selected_frames_per_minute':cohort*60/seconds,
                'all_frames':total,'selected_frames':cohort}
  observed=collections.Counter()
  for asset in p['assets']:
   for folder in (root/asset).glob('*/*/*'):
    for filename,ts in [('native-faces.json','finished'),('error.json','observed')]:
     path=folder/filename
     try:
      if not left<path.stat().st_mtime<=right+10:continue
      row=json.loads(path.read_bytes())
     except (OSError,ValueError):continue
     if left<row.get(ts,0)<=right:
      if filename=='error.json':observed['error_receipts']+=1
      elif row['native_progress']['complete']:observed['complete_receipts']+=1
      else:observed['pending_receipts']+=1
  outcomes[name]=observed
before,after=counts['before'],counts['trial']
improved=bool(paired['extra_complete'] and after['selected_frames']>before['selected_frames']>0
              and after['all_frames']>before['all_frames']>0)
print(json.dumps({'ready':True,'pid':pid,'seconds_per_window':seconds,'counts':counts,'pair_receipts':paired,
                  'retained_receipt_outcomes':outcomes,'speedup_observed':improved}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('--seconds', type=int, choices=(120, 180, 300), default=300)
    args = parser.parse_args()
    try:
        result = remote('pumped-piglet', READ, {**json.loads(args.trial.read_bytes()), 'seconds': args.seconds})
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.stderr.strip()[-850:]) from None
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
