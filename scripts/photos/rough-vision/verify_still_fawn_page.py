"""Verify a committed Still-Fawn clip against the original Piglet renderer."""
import argparse
import json
from pathlib import Path

from enrichment_client import remote
from enrichment_repository import encoded
from rollout_io import seal

READ = r"""
import json, pathlib, subprocess, sys
p = json.load(sys.stdin)
code = '''
import json, pathlib, sys, tempfile
p = json.load(sys.stdin)
sys.path.insert(0,p['release'])
from general_scale_views import render
from general_scale_contract import scoped_input
from rollout_io import pin
from enrichment_server import connect
from PIL import Image, ImageChops
with connect() as db:
    row = db.execute("SELECT payload FROM household_video_action_evaluation.rough_tasks "
                     "WHERE id=%s AND profile='general-daft-library-v1'", (p['task'],)).fetchone()
if not row or row[0]['render_host']!='Still-Fawn' or row[0]['render_engine']!='Daft':
    raise ValueError('committed_still_fawn_task_missing')
work = row[0]
source = pathlib.Path(work['root'])
parent = json.loads(pathlib.Path(work['parent']).read_bytes())
value = scoped_input(parent,work['scope_id'])
actual = json.loads((source/'input.json').read_bytes())
if actual['asset']!=work['asset'] or pin(source/'input.json')!=work['input_digest']:
    raise ValueError('rendered_input_owner')
with tempfile.TemporaryDirectory() as folder:
    local = pathlib.Path(folder)
    render(value,None,local)
    for page in actual['images']:
        name = page['file']
        if pin(source/name)!=page['sha256']:
            raise ValueError('stored_page_changed')
        with Image.open(source/name) as a, Image.open(local/name) as b:
            if a.size!=b.size or ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox():
                raise ValueError('different_rendered_pixels')
print(json.dumps({'task':p['task'],'host':work['render_host'],'engine':work['render_engine'],
                  'pages':len(actual['images']),'pixel_equality':True}))
'''
run = subprocess.run([p['server_python'],'-c',code],input=json.dumps(p),capture_output=True,text=True,timeout=15)
if run.returncode:
    print(run.stderr, file=sys.stderr)
    raise SystemExit(run.returncode)
print(run.stdout)
"""


def main() -> None:
    """Run the check on Piglet without moving retained media to the CLI."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--release',type=Path,required=True)
    parser.add_argument('--admission',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    config = json.loads(args.plan.read_bytes())['transport_config']
    release = json.loads(args.release.read_bytes())
    task = json.loads(args.admission.read_bytes())['result']['preparation']['child_ids'][0]
    result = remote('pumped-piglet', READ, {
        'server_python':config['server_python'],'release':release['root'],'task':task})
    seal(args.output,encoded(result))
    print(json.dumps(result))


if __name__ == '__main__':
    main()
