"""Finite Daft backfill: bounded async rows, durable source receipts, no blind retry."""
import asyncio
from contextlib import asynccontextmanager
import fcntl
import json
from pathlib import Path
import sys
import time
import daft
from enrichment_client import Client
from enrichment_repository import encoded
from rollout_io import seal

@asynccontextmanager
async def slot(root: Path, count: int):
    """Bound actual side effects across Daft partitions and worker processes."""
    root.mkdir(parents=True,exist_ok=True)
    while True:
        for index in range(count):
            handle=(root/str(index)).open('a')
            try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:handle.close();continue
            try:yield
            finally:fcntl.flock(handle,fcntl.LOCK_UN);handle.close()
            return
        await asyncio.sleep(.2)

def preflight(plan: dict, asset: str, root: Path) -> dict:
    """Read existing GPS context once; failures are not silently treated as absent."""
    path=root/'location-preflight.json'
    if path.exists():return json.loads(path.read_bytes())
    for attempt in range(3):
        try:
            with Client(plan['config'],plan['release']) as client:
                result=client.call('location_preflight',asset=asset)['result']
            break
        except (OSError,RuntimeError,TimeoutError):
            if attempt==2:raise
            time.sleep(attempt+1)  # Read-only preflight; no provider or queue mutation.
    if not result['eligible'] and result['availability']['recorded_location']=='read_error':
        raise RuntimeError('location_metadata_read_error')
    seal(path,encoded(result));return result

async def command(args: list[str], log: Path) -> None:
    """Await a real subprocess without blocking the bounded Daft async executor."""
    log.parent.mkdir(parents=True,exist_ok=True)
    with log.open('ab') as stream:
        process=await asyncio.create_subprocess_exec(*args,stdout=stream,stderr=stream)
        code=await process.wait()
    if code:raise RuntimeError('subprocess_failed_'+str(code))

def main(path: Path) -> None:
    plan=json.loads(path.read_bytes());root=Path(plan['output']);root.mkdir(parents=True,exist_ok=True)
    mode='face-reconciliation' if plan.get('face_only') else 'preflight-reconciliation' if plan.get('preflight_only') else 'backfill'
    with (root/(mode+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        execute_backfill(plan,root,mode)

def execute_backfill(plan: dict, root: Path, mode: str) -> None:
    """Execute a finite manifest while the caller holds the run lock."""
    source=Path(__file__).resolve().parent
    workers=plan['backfill_workers']
    if type(workers) is not int or not 1<=workers<=8:raise ValueError('bounded_backfill_workers')
    manifest=plan['backfill_manifest']

    async def process_item(raw: str) -> str:
        item=json.loads(raw);asset=item['asset'];kind=item['kind'];out=root/kind/asset
        out.mkdir(parents=True,exist_ok=True)
        done=out/'complete.json'
        try:
            if done.exists():
                if kind=='faces' and (plan.get('face_only') or not (out/'identity-sync.json').exists()):
                    await command([sys.executable,str(source/'repair_video_face_identities.py'),'--asset',asset,
                        '--output',str(out),'--sync-links'],out/'worker.log')
                return done.read_text()
            if kind=='faces':
                args=[sys.executable,str(source/'repair_video_face_identities.py'),'--asset',asset,'--output',str(out)]
                await command(args,out/'worker.log')
                await command(args+['--apply'],out/'worker.log')
                await asyncio.sleep(3)
                await command(args+['--sync-links'],out/'worker.log')
                state=json.loads((out/'readback.json').read_bytes())
                value={'asset':asset,'kind':kind,'status':'recognition_submitted',
                    'frames':len(state['frames']),'faces':sum(len(f['faces']) for f in state['frames']),
                    'assigned_faces':sum(bool(f['person']) for row in state['frames'] for f in row['faces'])}
            else:
                context=await asyncio.to_thread(preflight,plan,asset,out)
                if not context['eligible']:
                    value={'asset':asset,'kind':kind,'status':'skipped_no_saved_location'}
                elif plan.get('preflight_only'):
                    raise RuntimeError('location_present_resume_required')
                else:
                    child={k:v for k,v in plan.items() if k not in ('backfill_manifest','backfill_workers')}
                    child.update(refresh_asset=asset,refresh_id=plan['profile'],owner=plan['profile']+'-'+asset,
                                 output=str(out/'refresh'),drain_max_tasks=1)
                    child_path=out/'plan.json';seal(child_path,encoded(child))
                    await command([sys.executable,str(source/'general_scale_worker.py'),str(child_path)],out/'worker.log')
                    receipt=json.loads((out/'refresh/refresh-complete.json').read_bytes())
                    value={'asset':asset,'kind':kind,'status':'complete','scopes':len(receipt['results'])}
            seal(done,encoded(value))
        except Exception as exc:
            value={'asset':asset,'kind':kind,'status':'needs_review','error':type(exc).__name__,'detail':str(exc)[:160]}
            (out/('failure-'+str(time.time_ns())+'.json')).write_bytes(encoded(value))
        print(json.dumps(value),flush=True)
        return json.dumps(value)

    @daft.func(return_dtype=daft.DataType.string(),use_process=False,max_concurrency=workers,max_retries=0)
    async def process(raw: str) -> str:
        async with slot(root/'slots',workers):
            return await process_item(raw)

    results=[]
    for kind,key in (('faces','face_candidates'),('descriptions','description_candidates')):
        if plan.get('face_only') and kind!='faces':continue
        if plan.get('preflight_only') and kind!='descriptions':continue
        rows=[{'item':json.dumps({'asset':r['asset'],'kind':kind})} for r in manifest[key]
              if kind=='faces' or (r['whole_video_saved'] and r['scopes_without_gps_adapter'])]
        if plan.get('preflight_only'):
            rows=[r for r in rows if (lambda d: not (d/'complete.json').exists()
                  and not (d/'plan.json').exists() and any(d.glob('failure-*.json')))
                  (root/kind/json.loads(r['item'])['asset'])]
        if rows:
            frame=daft.from_pylist(rows).select(process(daft.col('item')).alias('result'))
            results.extend(json.loads(r['result']) for r in frame.to_arrow().to_pylist())
    report=encoded({'profile':plan['profile'],'results':results,
         'engine':'Daft','max_concurrency':workers,'needs_review':sum(r['status']=='needs_review' for r in results)})
    # Preserve each run while allowing a resume to resolve earlier review rows.
    seal(root/'run-reports'/(str(time.time_ns())+'.json'),report)
    latest=root/(mode+'-complete.json')
    temporary=latest.with_suffix('.tmp');temporary.write_bytes(report);temporary.replace(latest)

if __name__=='__main__':main(Path(sys.argv[1]))
