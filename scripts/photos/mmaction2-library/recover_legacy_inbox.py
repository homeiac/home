"""Serial server-owned consumer of exact retained-custody packages from optional workers."""
import fcntl
import json
from pathlib import Path
import subprocess
import signal
import sys
import time

from recover_legacy import sha, save,replace_state
from source_inputs import database


def main(base: Path) -> None:
    lock=(base/'inbox.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    expected=sha(Path(__file__).with_name('recover_legacy.py'))
    stopped=False
    def stop(*_):
        nonlocal stopped
        stopped=True
    signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
    while not stopped:
        for ready in sorted(base.glob('*/ready.json')):
            if stopped:break
            root=ready.parent
            if (root/'indexed.json').exists() or (root/'held.json').exists():continue
            retry=json.loads((root/'retry.json').read_bytes()) if (root/'retry.json').exists() else {'attempts':0,'next_try':0}
            if retry['next_try']>time.time():continue
            began=time.time()
            try:
                packet=json.loads((root/'packet.json').read_bytes())
                pins=json.loads(ready.read_bytes())
                if pins['code_sha256']!=expected or sha(root/'recover_legacy.py')!=expected or pins['packet_sha256']!=sha(root/'packet.json') or pins['archive_sha256']!=sha(root/'custody.tar'):
                    raise ValueError('inbox_package_pin')
                active={'observed':time.time(),'stage':'legacy_custody_acceptance','worker':'piglet-custody','backend':'cpu','asset':packet['asset']}
                replace_state(base/'active.json',active)
                if not (root/'acceptance-result.json').exists():
                    with (root/'inbox.log').open('a') as log:
                        subprocess.run(['/usr/bin/python3',str(root/'recover_legacy.py'),str(root),'--commit'],check=True,stdout=log,stderr=subprocess.STDOUT,timeout=300)
                result=json.loads((root/'acceptance-result.json').read_bytes())
                with database() as db:
                    row=db.execute('''SELECT e.confirmed,p.source_version,p.payload_digest,p.samples,
                        e.descriptor_sha256,e.output_sha256,e.source_version,e.accepted_at,v.binding_digest
                        FROM household_video_index.events e JOIN household_video_index.partitions p USING(asset)
                        JOIN household_video_index.provenance_data v USING(asset)
                        WHERE e.event=%s''',(result['event'],)).fetchone()
                    if not row or not row[0]:continue
                    envelope=json.loads(Path(packet['item']['manifest']).read_bytes())
                    qualified=json.loads((root/'qualified.json').read_bytes())
                    expected_row=(packet['item']['source_sha256'],envelope['sha256'],len(envelope['payload']['samples']),
                        qualified['descriptor_sha256'],packet['stage']['digest'],packet['source_version'],result['accepted_at'],sha(Path(packet['item']['actions'])))
                    if tuple(row[1:])!=expected_row or result['event']!=qualified['event']:
                        raise ValueError('recovery_pg_binding')
                    # Only our action component's blocked status is made eligible;
                    # native jobs/claim scheduling remain owned by the native pipeline.
                    db.execute("""UPDATE household_video_action_sources SET status='pending',reason=NULL,updated_at=%s
                        WHERE asset=%s AND source_version=%s AND status IN ('blocked_custody','blocked_binding')""",
                        (time.time(),packet['asset'],packet['source_version']))
                save(root/'indexed.json',{'observed':time.time(),'event':result['event'],'asset':packet['asset'],
                    'pg_frames':row[3],'native_new_completion':False,'new_model_calls':0})
            except Exception as error:
                failure={'observed':time.time(),'error':type(error).__name__,'detail':str(error)[:500]}
                if isinstance(error,subprocess.CalledProcessError):
                    children=[p for p in root.glob('failure-*.json') if p.stat().st_mtime>=began]
                    if children:failure['child']=json.loads(max(children).read_bytes())
                save(root/('inbox-error-'+str(time.time_ns())+'.json'),failure)
                held=isinstance(error,(ValueError,KeyError)) or failure.get('child',{}).get('error') in ('ValueError','KeyError')
                if held:save(root/'held.json',failure)
                else:
                    attempts=retry['attempts']+1
                    replace_state(root/'retry.json',{'attempts':attempts,'next_try':time.time()+min(3600,30*2**min(attempts-1,7)),'last_error':failure})
            finally:
                replace_state(base/'active.json',{'stage':'idle','observed':time.time(),'worker':'piglet-custody','backend':'cpu'})
        time.sleep(10)


if __name__=='__main__':main(Path(sys.argv[1]))
