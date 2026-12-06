#!/usr/bin/env python3
"""Qualify private API parity without printing filenames, asset IDs or payloads."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import urllib.error
import urllib.request
from urllib.parse import urlencode

HERE=Path(__file__).resolve().parent
CLI=HERE.parent/'rough-vision'/'video-summary'


def main():
    """Compare all six cases and completed catalogs against the retained service."""
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases',type=Path,required=True)
    p.add_argument('--token-file',type=Path,required=True)
    p.add_argument('--url',default='https://video-summary.app.home.panderosystems.com')
    args=p.parse_args()
    cases=json.loads(args.cases.read_bytes())
    if len(cases)!=6:raise ValueError('expected_six_private_acceptance_cases')
    env=dict(os.environ,VIDEO_SUMMARY_URL=args.url,VIDEO_SUMMARY_TOKEN_FILE=str(args.token_file.resolve()))
    legacy=dict(os.environ);legacy.pop('VIDEO_SUMMARY_URL',None);legacy.pop('VIDEO_SUMMARY_TOKEN_FILE',None)
    def lookup(environment,*arguments):
        return json.loads(subprocess.check_output([str(CLI),*arguments,'--json'],env=environment,stderr=subprocess.PIPE,timeout=180))
    checks=[]
    try:
        try:
            urllib.request.urlopen(args.url+'/v1/catalog',timeout=15)
            checks.append({'check':'unauthenticated_denied','passed':False})
        except urllib.error.HTTPError as e:
            checks.append({'check':'unauthenticated_denied','passed':e.code==401})
        for n,case in enumerate(cases,1):
            old=lookup(legacy,case['asset'])
            new=lookup(env,case['asset'])
            checks.append({'case':n,'check':'exact_response_parity','passed':old==new and len(new)==1})
            checks.append({'case':n,'check':'filename_and_immich_link','passed':lookup(env,case['filename'])==new and lookup(env,'https://immich.app.home.panderosystems.com/photos/'+case['asset'])==new})
        for name,arguments in [('completed_video_catalog',('list',)),('backfill_video_catalog',('list','--job','backfill')),('completed_frame_photos',('photos',))]:
            rows={};errors={}
            for route,environment in [('piglet',legacy),('kubernetes',env)]:
                try:rows[route]=lookup(environment,*arguments)
                except (OSError,ValueError,subprocess.SubprocessError) as error:
                    errors[route]=type(error).__name__
            checks.append({'check':name,'passed':not errors and rows['piglet']==rows['kubernetes'],
                           'counts':{route:len(value) for route,value in rows.items()},'route_errors':errors})
        accepted=subprocess.run(['python3',str(HERE.parent/'rough-vision'/'accept-video-summary.py'),'--cases',str(args.cases),'--command',str(CLI)],env=env,text=True,capture_output=True,timeout=1200)
        # The existing harness prints aggregate checks and case numbers only.
        authority=json.loads(accepted.stdout or accepted.stderr)
        checks.append({'check':'independent_authorities','passed':accepted.returncode==0,'report':authority})
    except (OSError,ValueError,subprocess.SubprocessError) as error:
        checks.append({'check':'harness','passed':False,'error_type':type(error).__name__})
    result={'passed':all(x['passed'] for x in checks),'checks':checks}
    print(json.dumps(result,indent=2))
    return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
