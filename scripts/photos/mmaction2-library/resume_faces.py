"""Resume checkpointed face work after a deployed transport fix; keep failure history."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

RUN = r'''import json,pathlib,subprocess,time
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/library')
active=json.loads((root/'face-active.json').read_bytes())
if active.get('stage')!='idle':raise ValueError('face_worker_not_idle')
subprocess.run(['systemctl','stop','household-mmaction-faces.service'],check=True,timeout=20)
retained=[]
for path in (root/'face-runs').glob('*/error.json'):
 destination=path.with_name('error-retained-'+str(time.time_ns())+'.json');path.rename(destination);retained.append(str(destination))
subprocess.run(['systemctl','start','household-mmaction-faces.service'],check=True,timeout=20)
subprocess.run(['systemctl','restart','household-mmaction-metrics.service'],check=True,timeout=20)
print(json.dumps({'retained_errors':retained,'source_claim_mutations':0,'frame_id_reset':False}))'''

if __name__ == '__main__':
    print(json.dumps(remote('pumped-piglet', RUN, {})))
