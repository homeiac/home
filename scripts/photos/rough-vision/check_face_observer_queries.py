"""Read face observer failure lines and time inventory versus receipt queries."""
import argparse
import json
import shlex
import subprocess

import query_video_example  # Registers the protected transport path.
from start_handoff import ssh

READ = r'''
import json,pathlib,re,subprocess,sys,time
packet=json.load(sys.stdin)
unit='household-video-face-backfill.service'
cmd=subprocess.check_output(['systemctl','show',unit,'-p','ExecStart','--value'],text=True)
path=re.search(r'/usr/bin/python3 (\S+)/face_backfill.py ',cmd)[1]
sys.path.insert(0,path)
from source_inputs import database
import face_backfill
journal=subprocess.check_output(['journalctl','-u',unit,'-n','150','--no-pager','-o','cat'],text=True)
failures=[line.strip() for line in journal.splitlines() if any(
 marker in line for marker in ('rows = observe','inventory_rows =','linked =','QueryCanceled','OperationalError'))][-14:]
out={'release':pathlib.Path(path).name,'failure_lines':failures}
if packet['diagnose_postgres']:
 from collections import Counter
 from threading import Event, Thread
 from source_inputs import pooled_database
 waits=Counter()
 stop=Event()
 def sample_waits():
  with database() as sampler:
   sampler.autocommit=True
   while not stop.is_set():
    rows=sampler.execute("""SELECT coalesce(wait_event_type,'running'),coalesce(wait_event,'CPU or between waits')
     FROM pg_stat_activity WHERE pid<>pg_backend_pid() AND state='active'
       AND (application_name='face-observer-diagnostic' OR query LIKE '%%native_face_frames r%%')""").fetchall()
    waits.update(rows)
    stop.wait(.075)
 def read_backend():
  start=time.monotonic()
  with database() as db:
   elapsed=time.monotonic()-start
   return round(elapsed*1000,2),db.execute('SELECT pg_backend_pid()').fetchone()[0]
 direct=[read_backend()[0] for _ in range(3)]
 with pooled_database() as pool:
  pool.wait(timeout=10)
  leases=[read_backend() for _ in range(3)]
 out['connections']={'direct_open_ms':direct,'warm_pool_checkout_ms':[v[0] for v in leases],
                     'distinct_backends_for_three_sequential_leases':len({v[1] for v in leases})}
 plans=[]
 sampler=Thread(target=sample_waits,daemon=True)
 sampler.start()
 try:
  with database() as db:
   db.execute('SET TRANSACTION READ ONLY')
   db.execute("SET LOCAL statement_timeout='20s'")
   db.execute("SET LOCAL application_name='face-observer-diagnostic'")
   for offset in (0,480,960):
    assets=[r[0] for r in db.execute(face_backfill.OBSERVER_PARTITIONS+' OFFSET %s LIMIT 48',(offset,)).fetchall()]
    with db.transaction():
     plan=db.execute('EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) '+face_backfill.OBSERVER_LINKS,(assets,)).fetchone()[0][0]
    def indexes(node):
     here=[node['Index Name']] if 'Index Name' in node else []
     return here+[name for child in node.get('Plans',[]) for name in indexes(child)]
    top=plan['Plan']
    plans.append({'seconds':round(plan['Execution Time']/1000,3),'rows':top['Actual Rows'],
                  'shared_blocks_read':top['Shared Read Blocks'],'shared_blocks_hit':top['Shared Hit Blocks'],
                  'indexes':sorted(set(indexes(top)))})
 finally:
  stop.set()
  sampler.join(3)
 out['receipt_page_plans']=plans
 out['postgres_wait_samples']=[{'kind':kind,'event':event,'samples':count} for (kind,event),count in waits.most_common()]
if packet['time_queries']:
 if hasattr(face_backfill,'read_observation'):
  start=time.monotonic()
  inventory,links=face_backfill.read_observation()
  out['paged_projection']={'inventory_assets':len(inventory),'receipt_rows':len(links),
                           'seconds':time.monotonic()-start}
 else:
  start=time.monotonic()
  try:
   with database() as db:
    db.execute('SET TRANSACTION READ ONLY')
    db.execute("SET LOCAL statement_timeout='8s'")
    rows=db.execute(face_backfill.LINKS.format(restriction='')).fetchall()
   out['legacy_receipt_read']={'rows':len(rows),'seconds':time.monotonic()-start}
  except Exception as error:
   out['legacy_receipt_read']={'error':type(error).__name__,'seconds':time.monotonic()-start}
print(json.dumps(out))
'''


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--time-queries',action='store_true')
    parser.add_argument('--diagnose-postgres',action='store_true',help='Compare pool checkout and query execution on three small pages')
    args=parser.parse_args()
    command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3', '-c', READ])]
    try:
        result = subprocess.run(command, input=json.dumps({'time_queries':args.time_queries,
                                                            'diagnose_postgres':args.diagnose_postgres}),
                                text=True, capture_output=True, check=True, timeout=90)
    except subprocess.TimeoutExpired:
        raise SystemExit('Face observer diagnostic exceeded 90 seconds.') from None
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'observer check failed')[-1000:]) from None
    print(json.dumps(json.loads(result.stdout),indent=2))


if __name__=='__main__':
    main()
