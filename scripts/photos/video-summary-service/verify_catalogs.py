#!/usr/bin/env python3
"""Check each Kubernetes catalog without media payloads or a host fallback."""
import argparse
import json
import os
from pathlib import Path
from video_summary_service.client import request


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--token-file',type=Path,required=True)
    args=parser.parse_args()
    os.environ['VIDEO_SUMMARY_TOKEN_FILE']=str(args.token_file)
    reports=[]
    for path,params in [('catalog',{}),('catalog',{'job':'backfill'}),('photos',{'profile':'general-gps-backfill-947c0ed75e1e63ecdc5c'})]:
        try:
            rows=request(path,**params)
            report={'catalog':path,'params':params,'available':True,'count':len(rows)}
        except (OSError,ValueError,RuntimeError) as error:
            report={'catalog':path,'params':params,'available':False,'error_type':type(error).__name__}
        reports.append(report)
    print(json.dumps(reports,indent=2))
    return 0 if all(r['available'] for r in reports) else 1


if __name__=='__main__':raise SystemExit(main())
