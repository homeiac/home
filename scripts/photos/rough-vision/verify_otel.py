"""Trace a real Daft source-binding read and verify its served Tempo trace."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import daft
from rollout_telemetry import Telemetry

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--input',type=Path,required=True);a=p.parse_args()
    root=a.root
    @daft.func(return_dtype=daft.DataType.string())
    def check(path:str)->str:
        telemetry=Telemetry(root,'mac-intake','mac/cpu')
        with telemetry.span('source.verify_inventory',scope='633',profile='rough-rollout-v1') as span:
            with telemetry.span('source.read_manifest'):
                raw=Path(path).read_bytes();data=json.loads(raw)
            with telemetry.span('source.validate_membership'):
                if len(data['rows'])!=633 or len({r['asset'] for r in data['rows']})!=633:raise ValueError('scope')
                digest=hashlib.sha256(raw).hexdigest()
            result={'trace_id':format(span.get_span_context().trace_id,'032x'),'input_sha256':digest,'rows':633}
        result['export']=telemetry.flush()
        return json.dumps(result)
    frame=daft.from_pylist([{'path':str(a.input.resolve())}])
    result=json.loads(frame.select(check(frame['path']).alias('result')).to_arrow().to_pylist()[0]['result'])
    a.root.mkdir(parents=True,exist_ok=True)
    (a.root/'export-receipt.json').write_text(json.dumps(result,indent=2))
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    route='/api/v1/namespaces/monitoring/services/http:photo-tempo:3200/proxy/api/traces/'+result['trace_id']
    for attempt in range(12):
        r=subprocess.run(['kubectl','--request-timeout=10s','get','--raw',route],env=env,capture_output=True,text=True,timeout=15)
        if r.returncode==0:
            value=json.loads(r.stdout);groups=value.get('batches',value.get('resourceSpans',[]))
            spans=[s for b in groups for g in b.get('scopeSpans',b.get('instrumentationLibrarySpans',[])) for s in g['spans']]
            names={s['name'] for s in spans}
            if {'source.verify_inventory','source.read_manifest','source.validate_membership'}<=names:
                (a.root/'tempo-readback.json').write_text(json.dumps(value,indent=2))
                result['tempo_readback_verified']=True;result['span_names']=sorted(names);break
        time.sleep(2)
    else:raise RuntimeError('trace_readback_unverified')
    (a.root/'verification.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))

if __name__=='__main__':main()
