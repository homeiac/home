#!/usr/bin/env python3
"""Report only exporter state, counts and error classes; never receipt contents."""
import json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import remote
print(json.dumps(remote('pumped-piglet',r'''
import json,subprocess
from pathlib import Path
result={}
for unit in ('video-summary.socket','video-summary-receipts.service','video-summary-receipts.timer'):
 result[unit]=subprocess.run(['systemctl','show',unit,'-p','ActiveState','-p','SubState','-p','Result'],text=True,capture_output=True).stdout
log=subprocess.run(['journalctl','-u','video-summary-receipts.service','-n','25','--no-pager','-o','cat'],text=True,capture_output=True).stdout
result['error_frames']=[line.strip() for line in log.splitlines() if 'export_receipts.py' in line and 'line ' in line]
result['errors']=[line for line in log.splitlines() if line.startswith(('ModuleNotFoundError:','psycopg.errors.','ValueError:','Receipt refresh:','Registered preparation receipts:'))]
result['release_installed']=Path('/opt/video-summary-receipts/current').exists()
print(json.dumps(result))
''',{})))
