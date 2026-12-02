"""Run two disposable Mac chunks with the exact prepared runtime and models."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--bundle',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
a=p.parse_args();cfg=json.loads((a.bundle/'runtime.json').read_bytes())
pins={key:{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in Path(cfg['parameters'][key]).iterdir() if f.is_file()}
      for key in ('person_models','pose_models')}
pinfile=a.output.with_suffix('.model-pins.json');pinfile.write_text(json.dumps(pins,sort_keys=True))
argv=[cfg['python'],str(Path(__file__).with_name('qualify_generated_chunks.py')),
      '--root',str(a.output),'--python',cfg['python'],'--module-root',str(a.bundle/'library'),
      '--perf-root',str(a.bundle/'perf'),'--model-pins',str(pinfile),
      '--backend','mac-slave/cpu','--workers','2','--deadline',str(time.time()+600)]
for key,value in cfg['parameters'].items():argv+=['--'+key.replace('_','-'),value]
subprocess.run(argv,check=True,env={**os.environ,'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONDONTWRITEBYTECODE':'1'})
