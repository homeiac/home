"""Merge optional Mac snapshots only when their native source bindings still match."""
import copy
import hashlib
import json
import math
from pathlib import Path
import time

# Independently reviewed inspector. A later inspector must be qualified before
# its external snapshots are accepted; changing storage location is not proof.
VALIDATORS = {'c43cf21dd7dd4ada59ac63a167ec05d401ec93835eb1245ce50776d6496e879a'}
READERS = {'5cb094017b9eb0eb6be85321d055bb19a60e70dd9f07f039bd2f2b3bde1a257d'}


def load(directory):
    by_asset = {}
    for path in sorted(Path(directory).glob('*.json')):
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != path.stem:
            continue
        doc = json.loads(raw)
        execution = doc.get('execution', {})
        if (doc.get('validator_sha256') not in VALIDATORS
                or doc.get('reader_sha256') not in READERS
                or not isinstance(execution, dict)
                or execution.get('validator_frozen_bytes_sha256') != doc.get('validator_sha256')
                or execution.get('reader_before_sha256') != doc.get('reader_sha256')
                or execution.get('reader_after_sha256') != doc.get('reader_sha256')
                or doc.get('verification') != 'native_stage_digest_and_frame_presence'
                or not isinstance(doc.get('host'), str) or not doc['host']
                or type(doc.get('observed')) not in (int, float)
                or not math.isfinite(doc['observed']) or not 0 < doc['observed'] <= time.time() + 5
                or not isinstance(doc.get('videos'), list)):
            continue
        for row in doc['videos']:
            proof = {'path': str(path), 'sha256': path.stem, 'host': doc['host'],
                     'validator_sha256': doc['validator_sha256'], 'observed': doc['observed']}
            if row.get('custody_host') != doc['host']:
                continue
            if row.get('asset') not in by_asset or row.get('checked_at', 0) > by_asset[row['asset']][0].get('checked_at', 0):
                by_asset[row['asset']] = (row, proof)
    return by_asset


def bound(stage, records, *, canonical=None):
    proofs = stage.get('receipts')
    if stage.get('state') != 'recorded' or not isinstance(proofs, list) or not proofs:
        return False
    for proof in proofs:
        native = proof.get('native_stage')
        if (not isinstance(native, dict) or native not in records
                or proof.get('path') != native.get('reference')
                or proof.get('sha256') != native.get('digest')
                or (canonical and proof['path'] != canonical)):
            return False
    return True


def merge(row, records, external, canonical):
    """Never represent remote snapshot custody as current local file presence."""
    if row['asset'] not in external:
        return row
    other, proof = external[row['asset']]
    checked = other.get('checked_at')
    if (other.get('source_version') != row['source_version'] or other.get('source') != row['source']
            or type(checked) not in (int, float) or not math.isfinite(checked)
            or not 0 < checked <= proof['observed'] + 5):
        return row
    joint_ok = bound(other.get('joints', {}), records, canonical=canonical)
    for stage in ('frames', 'joints', 'actions'):
        if row[stage]['state'] == 'recorded':
            continue
        value = other.get(stage, {})
        valid = joint_ok if stage == 'actions' else bound(value, records, canonical=canonical if stage == 'joints' else None)
        if not valid or value.get('state') != 'recorded':
            continue
        if stage == 'actions' and any(p.get('source_sha256') != other['joints'].get('source_sha256') for p in [other.get('frames', {})] if p.get('state') == 'recorded'):
            continue
        local = row[stage]
        row[stage] = copy.deepcopy(value)
        row[stage].update(state='recorded_on_mac', custody_host=proof['host'],
                          external_checked_at=checked, external_proof=proof, piglet_check=local)
    return row
