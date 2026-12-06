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
    args=parser.parse_args()
    command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3', '-c', READ])]
    try:
        result = subprocess.run(command, input=json.dumps({'time_queries':args.time_queries}),
                                text=True, capture_output=True, check=True, timeout=90)
    except subprocess.TimeoutExpired:
        raise SystemExit('Face observer diagnostic exceeded 90 seconds.') from None
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'observer check failed')[-1000:]) from None
    print(json.dumps(json.loads(result.stdout),indent=2))


if __name__=='__main__':
    main()
