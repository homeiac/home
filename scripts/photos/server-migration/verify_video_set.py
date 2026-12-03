"""Independently verify completed source identities, indexed observations and all frames."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from check_video_asset import verify

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('assets',nargs='+');args=parser.parse_args()
    def check(asset):
        try:return verify(asset,True)
        except RuntimeError as error:return {'asset':asset,'error':str(error)}
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(check,args.assets))
    failures=[r for r in results if 'error' in r];rows=[r for r in results if 'error' not in r]
    result={'verified_complete_videos':len(rows),'indexed_observations':sum(r['pg_observations'] for r in rows),
        'verified_frame_files':sum(len(r['verified_pg_frames']) for r in rows),'failures':failures,
        'assets':[{'asset':r['asset'],'frames':len(r['verified_pg_frames']),'observations':r['pg_observations'],
                  'receipt':r['verification_receipt']} for r in rows]}
    Path('/private/tmp/video-set-verified.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
    if failures:raise SystemExit(1)
