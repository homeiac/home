"""Reusable campaign readback and one-shot worker entry point."""
import argparse
import json
from pathlib import Path
import sys
from rollout_worker import bridge

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--op',default='status',choices=['status','refresh'])
    a=p.parse_args();print(json.dumps(bridge(json.loads(a.config.read_bytes()),op=a.op),indent=2))
