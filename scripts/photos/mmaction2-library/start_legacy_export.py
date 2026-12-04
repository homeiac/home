"""Start a finite optional Mac Daft exporter with frozen source and server inventory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

if __name__=='__main__':
    here=Path(__file__).resolve().parent;repo=here.parents[2]
    inventory=Path('/private/tmp/mmaction2-evidence/legacy-custody-inventory.json')
    names=('export_legacy_custody.py','prepare_legacy_custody.py','inspect_native_outbox.py','recover_legacy.py')
    files={str((here/n).relative_to(repo)):(here/n).read_bytes() for n in names}
    for name in ('scripts/photos/server-migration/start_handoff.py','proxmox/inventory.txt'):files[name]=(repo/name).read_bytes()
    revision=hashlib.sha256(json.dumps({k:hashlib.sha256(v).hexdigest() for k,v in files.items()},sort_keys=True).encode()+inventory.read_bytes()).hexdigest()
    root=Path('/private/tmp/mmaction2-evidence/custody-export-code')/revision
    root.mkdir(parents=True,exist_ok=True)
    if (root/'started.json').exists():raise ValueError('finite_export_already_started; inspect its receipt before restarting')
    for name,raw in files.items():
        target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists() and target.read_bytes()!=raw:raise ValueError('immutable_export_code')
        target.write_bytes(raw)
    # Freeze the scope separately; executor has no native selection/claim authority.
    (root/'inventory.json').write_bytes(inventory.read_bytes())
    python=Path('/Users/kumagopa/code/home/.worktrees/video-pod-agent/scripts/photos/daft-results/.venv/bin/python')
    with (root/'export.log').open('ab') as log:
        child=subprocess.Popen([str(python),str(root/'scripts/photos/mmaction2-library/export_legacy_custody.py'),str(root/'inventory.json')],
            stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    result={'root':str(root),'pid':child.pid,'inventory_sha256':hashlib.sha256(inventory.read_bytes()).hexdigest(),
            'candidates':len(json.loads(inventory.read_bytes())['candidates']),'role':'optional_mac_byte_export_only','acceptance_owner':'household-mmaction-custody.service'}
    (root/'started.json').write_text(json.dumps(result,sort_keys=True));Path('/private/tmp/mmaction2-evidence/custody-export-start.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
