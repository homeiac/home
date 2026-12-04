"""Capture exact independent review artifacts without rewriting their chronology."""
import argparse,json,time
from pathlib import Path
from rollout_io import pin,seal
from rollout_contract import encoded

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--review-root',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();rows=[]
 for source in sorted(a.review_root.rglob('*.json')):
  sha=pin(source);seal(a.output/'objects'/f'{sha}.json',source.read_bytes());rows.append({'source':str(source),'sha256':sha})
 receipt={'captured_at':time.time(),'artifacts':rows,'chronology':'This capture occurred after output inspection. Original artifacts retain their own registration, first-work, reference-freeze and review timestamps; no backdated capture or blind-review claim.'}
 target=a.output/f'capture-{time.time_ns()}.json';seal(target,encoded(receipt));print(json.dumps({'receipt':str(target),'sha256':pin(target),'artifacts':len(rows)}))
