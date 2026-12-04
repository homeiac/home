"""Activate the staged exporter independently of active action and face workers."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

RUN = r'''import json,subprocess,time
def pid(name):return subprocess.check_output(['systemctl','show','household-mmaction-'+name,'-p','MainPID','--value'],text=True).strip()
before={name:pid(name) for name in ('library','faces','metrics')}
subprocess.run(['systemctl','restart','household-mmaction-metrics.service'],check=True,timeout=20)
after={name:pid(name) for name in before}
if any(before[name]!=after[name] for name in ('library','faces')):raise ValueError('concurrent_worker_pid_changed')
print(json.dumps({'observed':time.time(),'before':before,'after':after}))'''

if __name__ == '__main__':
    print(json.dumps(remote('pumped-piglet', RUN, {})))
