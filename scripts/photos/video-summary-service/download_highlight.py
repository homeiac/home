"""Download a private original-video overlay from the Kubernetes API, without SSH."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlencode, urlsplit
import urllib.error
import urllib.request

from video_summary_service.client import DEFAULT_URL
from video_summary_service.highlights import identifiers


def main() -> None:
    """Use the existing consumer credential in memory; save only the HTML artifact."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset', action='append', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assets = identifiers(args.asset)
    base = os.environ.get('VIDEO_SUMMARY_URL', DEFAULT_URL).rstrip('/')
    parsed = urlsplit(base)
    if parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        parser.error('VIDEO_SUMMARY_URL requires an HTTPS origin')
    if args.output.exists():
        parser.error('Output already exists')
    url = base + '/v1/highlights?' + urlencode({'videos':','.join(assets), 'format':'html'})
    # Auth must be enforced before expensive rendering or private media access.
    try:
        urllib.request.urlopen(url, timeout=15)
    except urllib.error.HTTPError as error:
        if error.code != 401:
            raise RuntimeError('unexpected_unauthenticated_status') from error
    else:
        raise RuntimeError('unauthenticated_highlight_access')
    token = Path(os.environ['VIDEO_SUMMARY_TOKEN_FILE']).read_text().strip()
    request = urllib.request.Request(url, headers={'Authorization':'Bearer '+token})
    limit = 160 * 1024 * 1024
    with urllib.request.urlopen(request, timeout=300) as response:
        assert response.headers.get_content_type() == 'text/html'
        assert response.headers.get('Cache-Control') == 'no-store'
        assert response.headers.get('X-Content-Type-Options') == 'nosniff'
        body = response.read(limit+1)
        if len(body)>limit:
            raise ValueError('artifact_size_limit')
    snapshot = json.loads(body.decode().split('window.SHOWCASE=',1)[1].split(';</script>',1)[0])
    assert [clip['asset'] for clip in snapshot['clips']] == assets
    assert all(clip['original'].startswith('data:video/') for clip in snapshot['clips'])
    assert all('image' not in frame for clip in snapshot['clips'] for frame in clip['frames'])
    os.umask(0o077)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=args.output.parent, prefix='.highlight-', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(body)
        os.link(temporary, args.output)  # Never overwrite a pre-existing artifact.
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
    print(json.dumps({'output':str(args.output), 'bytes':len(body), 'sha256':hashlib.sha256(body).hexdigest(),
                      'videos':len(assets), 'unauthenticated_denied':True, 'frame_images':0}))


if __name__ == '__main__':
    main()
