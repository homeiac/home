"""Deterministic local status; never read credential contents."""
import json
from pathlib import Path
root=Path('/state')
result={}
for role in ('implementer','orchestrator'):
    p=root/role/'runner-status.json'
    result[role]=json.loads(p.read_text()) if p.exists() else {'state':'turn_running'}
result['control_files']=[p.name for p in (root/'control').glob('*') if p.is_file()]
print(json.dumps(result))
