"""Join remaining canonical attempts to retained remote requests, read only."""
import hashlib
import json
from pathlib import Path

if __name__=='__main__':
    claims=json.loads(Path('/private/tmp/video-remaining-native-claims.json').read_bytes())['claims']
    root=Path(json.loads(Path('/private/tmp/video-historical-index-inventory.json').read_bytes())['catalog']['runtime'])
    attempts={row['claim']['attempt']:row for row in claims if row['claim']}
    matches=[]
    for path in (root/'remote-dispatch').glob('*/package/job/request.json'):
        raw=path.read_bytes();request=json.loads(raw);claim=request.get('claim',{})
        if claim.get('attempt') not in attempts:continue
        native=attempts[claim['attempt']]['claim']
        if any(claim.get(k)!=native[k] for k in ('asset','attempt','generation','source_version')):
            raise ValueError('retained_request_claim_mismatch')
        base=path.parents[2]
        matches.append({'asset':claim['asset'],'attempt':claim['attempt'],'base':str(base),
            'request_sha256':hashlib.sha256(raw).hexdigest(),'backend':request['backend'],
            'metadata_files':[str(p.relative_to(base)) for pattern in ('*.json','fleet-control/*.json','returned/*.json') for p in base.glob(pattern)]})
    result={'matches':matches,'unmatched':[a for a in attempts if a not in {m['attempt'] for m in matches}]}
    Path('/private/tmp/video-remaining-claim-requests.json').write_text(json.dumps(result))
    print(json.dumps({'matched':len(matches),'unmatched':len(result['unmatched']),'examples':matches[:2]}))
