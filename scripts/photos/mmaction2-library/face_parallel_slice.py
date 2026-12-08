"""Use the existing source owner to admit disjoint extra Daft batches."""

from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


BATCH = 12
INVENTORY_DIGEST = """SELECT md5(string_agg(asset || ':' || source_version || ':' || payload_digest,
                                      ',' ORDER BY asset)) FROM household_video_index.partition_data"""


def next_batches(indices, samples, pending, cooling, limit):
    """Pick bounded, nonoverlapping ranges after the source owner's range."""
    first = (max(indices) // BATCH + 1) * BATCH
    for offset in range(first, min(len(samples), first + max(8, limit * 2) * BATCH), BATCH):
        if offset in cooling:
            continue
        selection = [i for i in range(offset, min(offset + BATCH, len(samples)))
                     if samples[i]['id'] in pending]
        if selection:
            yield offset, selection
            limit -= 1
            if not limit:
                return


def candidates(folder, config):
    from publish_result import durable
    from source_inputs import database, native_snapshot

    packet = json.loads((folder / 'packet.json').read_bytes())
    receipt = packet.get('input_receipt')
    if not receipt or not packet.get('indices'):
        return []
    if receipt['asset'] not in config['assets']:
        return []
    limit = config.get('extra_by_asset', {}).get(receipt['asset'], 1)
    raw = (Path(receipt['directory']) / 'input.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt['input_sha256']:
        raise ValueError('parallel_input_receipt_changed')
    spec = json.loads(raw)
    samples, indices = spec['samples'], packet['indices']
    first = (max(indices) // BATCH + 1) * BATCH
    window = samples[first:first + max(8, limit * 2) * BATCH]
    if not window:
        return []
    with database() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db.execute("SET LOCAL statement_timeout='4s'")
        inventory_digest = config.get('inventory_digest')
        if inventory_digest and db.execute(INVENTORY_DIGEST).fetchone()[0] != inventory_digest:
            return []
        current = db.execute('''SELECT p.source_version,b.binding_digest
            FROM household_video_index.partition_data p JOIN household_video_index.provenance_data b USING(asset)
            WHERE p.asset=%s''',(spec['asset'],)).fetchone()
        if current != (spec['source_sha256'], spec['binding_digest']):
            return []
        pending = dict(db.execute('''SELECT f.sample,f.frame_digest FROM household_video_index.frame_data f
            WHERE f.asset=%s AND f.sample=ANY(%s) AND NOT EXISTS (
              SELECT 1 FROM public.household_video_face_observer r
              WHERE r.asset=f.asset AND r.sample_id=f.sample AND r.source_sha256=%s AND r.complete)''',
            (spec['asset'],[sample['id'] for sample in window],spec['source_sha256'])).fetchall())
        if any(pending.get(s['id'],s['sha256']) != s['sha256'] for s in window):
            raise ValueError('parallel_frame_binding_changed')
        cooldowns = folder.parent / 'parallel-cooldowns'
        cooling = {int(p.stem) for p in cooldowns.glob('*.json')
                   if p.stem.isdecimal() and time.time() - p.stat().st_mtime < 900}
        chosen = list(next_batches(indices, samples, pending, cooling, limit))
        if not chosen:
            return []
        seeds = dict(db.execute('''SELECT sample_id,evidence->'native' FROM household_video_native_face_frames
            WHERE asset=%s AND source_version=%s AND sample_id=ANY(%s)
              AND evidence->>'binding_digest'=%s''',
            (spec['asset'],spec['source_version'],[samples[i]['id'] for _,group in chosen for i in group],spec['binding_digest'])).fetchall())

    cooldowns.mkdir(mode=0o700, exist_ok=True)
    job = next(job for job in native_snapshot()[0] if job['asset']==spec['asset']) if seeds else None
    extras = []
    for offset, selection in chosen:
        key = hashlib.sha256(json.dumps(selection).encode()).hexdigest()[:16]
        extra = folder.parent / key
        extra.mkdir(mode=0o700, exist_ok=True)
        registry = extra / 'faces' / (spec['asset'] + '.json')
        group_seeds = [seeds[samples[i]['id']] for i in selection if samples[i]['id'] in seeds]
        if group_seeds and not registry.exists():
            registry.parent.mkdir(exist_ok=True)
            durable(registry, {'asset':spec['asset'],'owner':job['owner'],
                               'fingerprint':spec['source_version'],'frames':group_seeds})
        durable(extra / 'packet.json', {'input_receipt': receipt, 'indices': selection})
        extras.append((extra, cooldowns / f'{offset}.json'))
    return extras


def run(folder: Path, config: dict) -> None:
    """Leave the main receipt under the source owner's control."""
    entry = config['original']
    command = [sys.executable, entry]
    expires = config['expires']
    if expires is not None and time.time() >= expires:
        os.execv(sys.executable, [*command, str(folder)])
    try:
        extras = candidates(folder, config)
    except Exception as error:
        print(json.dumps({'parallel_admission_error': type(error).__name__}), flush=True)
        extras = []
    if not extras:
        os.execv(sys.executable, [*command, str(folder)])

    from publish_result import durable
    started = time.time()
    with ExitStack() as stack:
        workers = []
        for sibling, cooldown in extras:
            output = stack.enter_context((sibling / 'run.log').open('a'))
            worker = stack.enter_context(subprocess.Popen([*command,str(sibling)],stdout=output,stderr=subprocess.STDOUT))
            workers.append((worker,sibling,cooldown))
        primary = subprocess.run([*command, str(folder)]).returncode
        for worker,sibling,cooldown in workers:
            secondary = worker.wait()
            result = sibling / 'native-faces.json'
            complete = secondary == 0 and result.exists() and json.loads(result.read_bytes())['native_progress']['complete']
            if complete:
                cooldown.unlink(missing_ok=True)
            else:
                durable(cooldown, {'state':'pending' if secondary == 0 else 'failed','observed':time.time()})
            durable(sibling / 'parallel-slice.json', {'started': started, 'finished': time.time(),
                    'primary_exit': primary,'sibling_exit': secondary,'sibling_complete': bool(complete)})
    raise SystemExit(primary)
