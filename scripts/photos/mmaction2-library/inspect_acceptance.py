"""Capture installed native acceptance source for read-only compatibility review."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import json,pathlib
root=pathlib.Path('/var/lib/household-video/coordinator-v1/adopter-library/cricket')
print(json.dumps({name:(root/name).read_text() for name in ('acceptance_index.py','remote_adoption.py','source_acceptance.py','execution_provenance.py','temporal_index.py')}))'''

if __name__ == '__main__':
    result = remote('pumped-piglet', READ, {})
    root = Path('/private/tmp/mmaction2-evidence/native-acceptance');root.mkdir(exist_ok=True)
    for name, content in result.items():
        (root/name).write_text(content)
        print(json.dumps({'file':str(root/name),'sha256':hashlib.sha256(content.encode()).hexdigest()}))
