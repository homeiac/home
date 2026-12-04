"""Finite optional Mac data export through Daft; the server owns all acceptance.

The input is a server-derived inventory. Losing the Mac pauses these transfers;
it cannot stop server dispatch or undo any already transferred source custody.
"""
import hashlib
import json
from pathlib import Path
import sys
import time

import daft
from prepare_legacy_custody import prepare,submit,remote,READ
from recover_legacy import save

VERIFY = r'''import hashlib,json,pathlib,sys
p=json.load(sys.stdin);root=pathlib.Path(p['root'])
if root.parent!=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/custody'):raise ValueError('custody_root_scope')
value=json.loads((root/'ready.json').read_bytes())
for key,name in [('code_sha256','recover_legacy.py'),('packet_sha256','packet.json'),('archive_sha256','custody.tar')]:
 if hashlib.file_digest((root/name).open('rb'),'sha256').hexdigest()!=value[key]:raise ValueError('server_custody_changed')
print(json.dumps(value))'''


def accepted(item: dict) -> dict | None:
    """Recognize an already accepted exact original source after a lost reply."""
    record=remote('pumped-piglet',READ,{'asset':item['asset']})
    claims=record['claim']
    if len(claims)!=1 or claims[0]['state']!='completed' or claims[0]['attempt']!=Path(item['attempt']).name:return None
    stages=[s for s in record['stages'] if s['stage']=='joints' and s['reference']==item['manifest'] and s['attempt']==claims[0]['attempt'] and s['source_version']==claims[0]['source_version']]
    matches=[e for e in record['outbox'] if e['state'] in ('pending','indexed') and any(e['source_version']==s['source_version'] and e['output_sha256']==s['digest'] and e['attempt']==s['attempt'] for s in stages)]
    if len(matches)==1:return {'already_native_accepted':matches[0]['event'],'asset':item['asset'],'bytes':0,'new_model_calls':0}
    return None


def verify_completed(value: dict, item: dict, inventory_pin: str) -> None:
    if value['inventory_sha256']!=inventory_pin:raise ValueError('export_inventory_changed')
    result=value['result']
    if result.get('already_native_accepted'):
        current=accepted(item)
        if not current or current['already_native_accepted']!=result['already_native_accepted']:raise ValueError('native_acceptance_changed')
    elif remote('pumped-piglet',VERIFY,{'root':result['root']})!=result['ready']:
        raise ValueError('server_ready_changed')


@daft.func(return_dtype=daft.DataType.string())
def export_one(value: str) -> str:
    item=json.loads(value)
    existing=accepted(item)
    if existing:return json.dumps(existing)
    packet,archive=prepare(item['asset'],Path(item['attempt']))
    return json.dumps(submit(packet,archive,True))


def main(inventory: Path) -> None:
    root=inventory.parent/'custody-export';root.mkdir(exist_ok=True)
    raw=inventory.read_bytes();pin=hashlib.sha256(raw).hexdigest()
    for item in json.loads(raw)['candidates']:
        completed=root/(item['asset']+'.json')
        if completed.exists():
            try:
                verify_completed(json.loads(completed.read_bytes()),item,pin)
                continue
            except (ValueError,KeyError):
                # Keep a damaged local receipt for audit; server/native validation
                # determines whether bytes already arrived, never file existence.
                completed.rename(completed.with_name(completed.name+'.invalid-'+str(time.time_ns())))
            except Exception as error:
                save(root/(item['asset']+'-verify-error-'+str(time.time_ns())+'.json'),{'observed':time.time(),'error':type(error).__name__,'detail':str(error)[:800]})
                print(json.dumps({'asset':item['asset'],'state':'verification_pending','error':type(error).__name__}),flush=True)
                continue
        started=time.time()
        try:
            for attempt in range(3):
                try:
                    frame=daft.from_pylist([{'packet':json.dumps(item)}])
                    result=json.loads(frame.select(export_one(frame['packet']).alias('receipt')).to_arrow().to_pylist()[0]['receipt'])
                    break
                except Exception:
                    if attempt==2:raise
                    time.sleep(5*(attempt+1))
            value={'inventory_sha256':pin,'started':started,'finished':time.time(),'daft':daft.__version__,'result':result}
            verify_completed(value,item,pin)
            save(completed,value)
            print(json.dumps({'asset':item['asset'],'state':'native_acceptance_exists' if result.get('already_native_accepted') else 'transferred','bytes':result['bytes']}),flush=True)
        except Exception as error:
            (root/(item['asset']+'-error.json')).write_text(json.dumps({'observed':time.time(),'error':type(error).__name__,'detail':str(error)[:800]}))
            print(json.dumps({'asset':item['asset'],'state':'export_failed','error':type(error).__name__}),flush=True)


if __name__=='__main__':main(Path(sys.argv[1]))
