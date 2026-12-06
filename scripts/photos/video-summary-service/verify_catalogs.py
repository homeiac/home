#!/usr/bin/env python3
"""Independently report each catalog route without exposing media payloads."""
import argparse,json,os,subprocess,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--token-file',type=Path,required=True);a=p.parse_args()
old=dict(os.environ);old.pop('VIDEO_SUMMARY_URL',None)
new=dict(old,VIDEO_SUMMARY_URL='https://video-summary.app.home.panderosystems.com',VIDEO_SUMMARY_TOKEN_FILE=str(a.token_file))
for name,args in [('videos',['list']),('backfill',['list','--job','backfill']),('photos',['photos'])]:
 rows={}
 for label,env in [('piglet',old),('kubernetes',new)]:
  start=time.monotonic()
  try:
   raw=subprocess.run([str(HERE.parent/'rough-vision'/'video-summary'),*args,'--json'],env=env,capture_output=True,text=True,timeout=180)
   if raw.returncode:raise RuntimeError('catalog_route_failed')
   rows[label]=json.loads(raw.stdout)
   report={'catalog':name,'route':label,'available':True,'count':len(rows[label])}
  except Exception as e:report={'catalog':name,'route':label,'available':False,'error_type':type(e).__name__}
  report['seconds']=round(time.monotonic()-start,2);print(json.dumps(report),flush=True)
 if len(rows)==2:print(json.dumps({'catalog':name,'exact_parity':rows['piglet']==rows['kubernetes']}),flush=True)
