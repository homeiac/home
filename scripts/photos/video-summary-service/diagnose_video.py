#!/usr/bin/env python3
"""Ask/register or replay a diagnosis; optionally inspect delivered HTML metadata."""
import argparse
import json
import os
from pathlib import Path
import re
import urllib.request

from video_summary_service.client import DEFAULT_URL
from video_summary_service.diagnosis import artifact_manifest


def html_manifest(path: Path, asset: str | None = None) -> dict:
    """Parse JSON only. Never run artifact JavaScript or fetch its media."""
    if path.stat().st_size > 140 * 1024 * 1024:
        raise ValueError('artifact_too_large')
    text = path.read_text()
    match = re.search(r'window\.SHOWCASE\s*=\s*', text)
    if match is None:
        raise ValueError('embedded_showcase_metadata_required')
    data, _ = json.JSONDecoder().raw_decode(text, match.end())
    clips = [clip for clip in data['clips'] if asset is None or clip['asset'] == asset]
    if len(clips) != 1:
        raise ValueError('select_one_artifact_asset')
    return artifact_manifest(clips[0])


def request(body: dict, endpoint: str = '/v1/diagnosis') -> dict:
    """Use the existing authenticated HTTPS service; no host deployment fallback."""
    from urllib.parse import urlsplit
    base = os.environ.get('VIDEO_SUMMARY_URL', DEFAULT_URL).rstrip('/')
    url = urlsplit(base)
    if (url.scheme != 'https' or not url.netloc or url.username or url.password
            or url.path or url.query or url.fragment):
        raise ValueError('invalid_service_origin')
    credential = Path(os.environ['VIDEO_SUMMARY_TOKEN_FILE']).read_text().strip()
    req = urllib.request.Request(base + endpoint, data=json.dumps(body).encode(),
        headers={'Authorization':'Bearer ' + credential,'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=150) as response:
        return json.load(response)


def main() -> None:
    """Print diagnostic metadata only; do not retain fetched summaries or media."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--query')
    mode.add_argument('--query-id')
    parser.add_argument('--revision', type=int)
    parser.add_argument('--params', type=Path)
    parser.add_argument('--html', type=Path)
    parser.add_argument('--asset', help='Select the video in a multi-video HTML artifact')
    args = parser.parse_args()
    if args.query_id and (not args.params or not args.revision):
        parser.error('Replay requires --params and --revision')
    body = ({'query':args.query} if args.query else
            {'query_id':args.query_id,'revision':args.revision,'params':json.loads(args.params.read_bytes())})
    if args.html:
        body['artifact'] = html_manifest(args.html, args.asset)
    print(json.dumps(request(body), indent=2))


if __name__ == '__main__':
    main()
