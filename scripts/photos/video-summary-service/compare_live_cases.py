#!/usr/bin/env python3
"""Compare private cases and report only case numbers and differing contract fields."""
import argparse,json,os,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cases',type=Path,required=True);p.add_argument('--token-file',type=Path,required=True);p.add_argument('--first-only',action='store_true');a=p.parse_args()
new=dict(os.environ,VIDEO_SUMMARY_URL='https://video-summary.app.home.panderosystems.com',VIDEO_SUMMARY_TOKEN_FILE=str(a.token_file))
old=dict(os.environ);old.pop('VIDEO_SUMMARY_URL',None)
cases=json.loads(a.cases.read_bytes());cases=cases[:1] if a.first_only else cases
for n,case in enumerate(cases,1):
 try:
  rows=[json.loads(subprocess.check_output([str(HERE.parent/'rough-vision'/'video-summary'),case['asset'],'--json'],env=env,stderr=subprocess.PIPE,timeout=180)) for env in (old,new)]
  if any(len(r)!=1 for r in rows):print(json.dumps({'case':n,'missing_result':True}),flush=True);continue
  left,right=(r[0] for r in rows)
  print(json.dumps({'case':n,'different_fields':[key for key in sorted(left.keys()|right.keys()) if left.get(key)!=right.get(key)],'old_preparation_status':left.get('saved_preparation',{}).get('status'),'new_preparation_status':right.get('saved_preparation',{}).get('status')}),flush=True)
 except (OSError,subprocess.SubprocessError,ValueError) as e:
  print(json.dumps({'case':n,'harness_error':type(e).__name__}),flush=True)
