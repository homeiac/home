"""Recover legacy frame metadata from exact, current retained face receipts."""
import copy

FIELDS=('geometry','sha256','source_sha256','time')
TIMING=('pts','time_base','origin_pts')


def recover(item: dict, frames: list[dict] | None = None,
            receipts: list[dict] | None = None) -> list[dict]:
    """Fill missing fields only; a receipt cannot overwrite conflicting evidence.

    Older native imports retain frame hashes and timestamps but omit geometry.
    Native face receipts retain that exact sample's geometry and source binding.
    No pixels, inference, identity propagation or database writes are involved.
    """
    frames=item.get('native_frames',[]) if frames is None else frames
    receipts=([link.get('source_record') or {} for link in item.get('linked_keyframes',[])]
              if receipts is None else receipts)
    candidates={}
    for receipt in receipts:
        evidence=receipt.get('evidence') or {};sample=evidence.get('sample') or {}
        if (any(receipt.get(k)!=item.get(k) for k in ('asset','source_version'))
                or any(evidence.get(k)!=item.get(k) for k in ('source_sha256','binding_digest'))
                or sample.get('id')!=receipt.get('sample_id')
                or sample.get('source_sha256')!=item.get('source_sha256')
                or not receipt.get('receipt_sha256') or any(k not in sample for k in (*FIELDS,*TIMING))):
            continue
        candidates.setdefault(sample['id'],[]).append((sample,receipt['receipt_sha256']))
    result=[]
    for frame in frames:
        metadata=frame.get('metadata') or {};matches=candidates.get(frame['sample'],[])
        # Multiple receipts are not silently ranked, even if their geometry agrees.
        if len(matches)!=1 or all(k in metadata for k in FIELDS):
            result.append(frame);continue
        sample,receipt_hash=matches[0]
        if (frame.get('asset')!=item.get('asset') or frame.get('frame_digest')!=sample['sha256']
                or any(frame.get(k)!=sample[k] for k in TIMING)
                or any(k in metadata and metadata[k]!=sample[k] for k in FIELDS)):
            result.append(frame);continue
        row=copy.deepcopy(frame)
        row['metadata']={**metadata,**{k:sample[k] for k in FIELDS}}
        row['metadata_recovery']={'source':'source_current_native_face_receipt',
                                  'receipt_sha256':receipt_hash,
                                  'fields':[k for k in FIELDS if k not in metadata]}
        result.append(row)
    return result
