"""Operate and verify the existing general adapter without a model call."""
import argparse
import json
from pathlib import Path
from enrichment_client import Client
from enrichment_repository import encoded
from rollout_io import seal


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--release',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--op',choices=('join','read','flush_traces','expire','admit_saved','admit_native'),required=True)
    parser.add_argument('--asset');parser.add_argument('--run');args=parser.parse_args()
    plan=json.loads(args.plan.read_bytes());release=json.loads(args.release.read_bytes())
    request={}
    if args.asset:request['asset']=args.asset
    if args.run:request['operation_id']=args.run
    with Client(plan['transport_config'],release) as client:
        result=client.call(args.op,**request)
        seal(args.output,encoded(result))
    print(json.dumps(result))


if __name__=='__main__':main()
