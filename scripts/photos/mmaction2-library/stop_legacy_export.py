"""Stop only the recorded optional byte-export process group before a code correction."""
import json
import os
from pathlib import Path
import signal
import subprocess
import time

if __name__=='__main__':
    receipt=json.loads(Path('/private/tmp/mmaction2-evidence/custody-export-start.json').read_bytes());pid=receipt['pid']
    result=subprocess.run(['/bin/ps','-p',str(pid),'-o','command='],capture_output=True,text=True,check=True)
    if receipt['root']+'/scripts/photos/mmaction2-library/export_legacy_custody.py' not in result.stdout or os.getpgid(pid)!=pid:
        raise ValueError('optional_export_process_identity_changed')
    os.killpg(pid,signal.SIGTERM)
    Path(receipt['root'],'stopped.json').write_text(json.dumps({'observed':time.time(),'pid':pid,'reason':'qualify existing native execution provenance reuse','server_services_changed':False}))
    print(json.dumps({'stopped_optional_export_pid':pid,'server_services_changed':False}))
