"""Read effective Darwin Daft concurrency through the production socket."""
import argparse
import json
import subprocess

from query_video_example import remote

CHECK = r'''
import json,re,subprocess,sys
unit=subprocess.check_output(['systemctl','show','household-video-face-backfill.service',
                             '-p','ExecStart','--value'],text=True)
match=re.search(r'/usr/bin/python3 (\S+)/face_backfill.py ',unit)
if not match:raise ValueError('unrecognized_face_service')
sys.path.insert(0,match[1])
from cricket.mac_face_transport import exchange
print(json.dumps(exchange({'ping':True})))
'''


def main() -> None:
    """Require the requested slots and actual overlapping successful work."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-slots',type=int)
    parser.add_argument('--min-overlap',type=int,default=0)
    args = parser.parse_args()
    try:
        result = remote('pumped-piglet',CHECK,{})
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'Mac face probe failed')[-1100:]) from None
    print(json.dumps(result,indent=2))
    if args.require_slots is not None and result.get('slots') != args.require_slots:
        raise SystemExit('Mac batch count does not match the trial.')
    if result.get('peak_overlap',0) < args.min_overlap:
        raise SystemExit('Not enough overlapping successful Mac batches observed yet.')


if __name__ == '__main__':
    main()
