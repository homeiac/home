"""Read the server-owned VM108 prerequisite result without triggering an action."""
import json
from pathlib import Path
from start_handoff import remote

READ=r'''import json,pathlib,subprocess,sys
p=json.load(sys.stdin);path=pathlib.Path(p['receipt']);out={'receipt_exists':path.is_file()}
if path.is_file():out['proof']=json.loads(path.read_bytes())
out['journal']=subprocess.check_output(['journalctl','--no-pager','-n','15','-u',p['unit'],'-o','cat'],text=True)
print(json.dumps(out))'''

if __name__=='__main__':
    ref=json.loads(Path('/private/tmp/video-vm108-quorum-selected.json').read_bytes());value=remote('fun-bedbug',READ,ref)
    Path('/private/tmp/video-vm108-quorum-current.json').write_text(json.dumps(value,indent=2))
    print(json.dumps(value))
