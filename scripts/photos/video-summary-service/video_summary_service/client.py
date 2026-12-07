"""One authenticated HTTPS route for saved summaries; no host-socket fallback."""
import json
import os
from pathlib import Path
from urllib.parse import urlencode, urlsplit
import urllib.request

DEFAULT_URL = 'https://video-summary.app.home.panderosystems.com'


def response(path: str, **params: str) -> dict:
    """Read the Kubernetes API using an existing operator-provisioned token file."""
    base=os.environ.get('VIDEO_SUMMARY_URL',DEFAULT_URL).rstrip('/')
    parsed=urlsplit(base)
    if parsed.scheme!='https' or not parsed.netloc or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
        raise ValueError('VIDEO_SUMMARY_URL requires an HTTPS origin')
    token_file=os.environ.get('VIDEO_SUMMARY_TOKEN_FILE')
    if not token_file:
        raise RuntimeError('Set VIDEO_SUMMARY_TOKEN_FILE to the existing private Kubernetes consumer-token file; Piglet fallback is retired.')
    token=Path(token_file).read_text().strip()
    req=urllib.request.Request(base+'/v1/'+path+'?'+urlencode(params),
                               headers={'Authorization':'Bearer '+token})
    with urllib.request.urlopen(req,timeout=150) as response:
        return json.load(response)


def request(path: str, **params: str) -> list[dict]:
    """Compatibility helper for clients that only consume result rows."""
    return response(path,**params)['results']
