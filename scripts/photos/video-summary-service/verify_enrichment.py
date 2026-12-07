#!/usr/bin/env python3
"""Check named narratives, motion and audio contracts through the normal API."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from video_summary_service.client import request


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases',type=Path,required=True,help='Private JSON cases: asset, expected_name, audio_status, optional likely_rubbing')
    parser.add_argument('--token-file',type=Path,required=True)
    args=parser.parse_args()
    os.environ['VIDEO_SUMMARY_TOKEN_FILE']=str(args.token_file)
    checks=[]
    for index,case in enumerate(json.loads(args.cases.read_bytes()),1):
        rows=request('videos',video=case['asset'])
        item=rows[0] if len(rows)==1 else {}
        merged=item.get('consolidated_summary',{})
        resolved=item.get('identity_resolved',{})
        name=case['expected_name']
        checks.append({'case':index,'check':'named_narrative_and_actor','passed':
            name in merged.get('narrative','') and any(p.get('name')==name for p in resolved.get('actor_identities',{}).values())})
        audio=merged.get('audio',{})
        checks.append({'case':index,'check':'saved_audio_contract','passed':audio.get('status')==case['audio_status']
            and audio.get('segments')==item.get('transcript_segments',[]) and bool(audio.get('saved_jobs'))})
        checks.append({'case':index,'check':'source_preparation','passed':item.get('saved_preparation',{}).get('status')=='verified'})
        if case.get('expected_group_names'):
            names=set(case['expected_group_names'])
            scopes=[resolved,*(c['identity_resolved'] for c in item.get('clips',[]))]
            groups=all(set(p['name'] for p in scope.get(field,{}).get('identity_group',{}).get('people',[]))==names
                       for scope in scopes for field in ('description','activity'))
            actions=merged.get('actions',{})
            checks.append({'case':index,'check':'saved_named_group_and_actions','passed':groups
                and actions.get('status')=='available' and actions.get('scene')==resolved.get('activity')
                and names <= {a.get('name') for a in actions.get('actors',[])}
                and resolved['description']['value'] in merged.get('narrative','')})
        if case.get('likely_rubbing'):
            events=item.get('statue_interaction_review',{}).get('rubbing_events',[])
            checks.append({'case':index,'check':'named_saved_rubbing','passed':any(
                e.get('actor_name')==name and e.get('rubbing_label')=='likely_rubbing' for e in events)
                and 'likely rubbing' in merged.get('narrative','')})
    passed=bool(checks) and all(c['passed'] for c in checks)
    print(json.dumps({'observed_at':datetime.now(timezone.utc).isoformat(),'passed':passed,'checks':checks},indent=2))
    return 0 if passed else 1


if __name__=='__main__':raise SystemExit(main())
