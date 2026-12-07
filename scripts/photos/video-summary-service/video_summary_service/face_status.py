"""One receipt-based completion rule shared by API results and diagnosis."""


def processing_status(frames: list[dict], receipts: list[dict]) -> dict:
    """Count completed retained samples, not face boxes or successful names."""
    members={frame['sample'] for frame in frames}
    verified={}
    for frame in receipts:
        sample=frame['sample_id']
        if sample not in members or sample in verified:continue
        evidence=frame.get('evidence') or {}
        native=evidence.get('native') or {}
        faces=native.get('faces')
        detected=native.get('state')=='detected'
        recognized=(evidence.get('recognition') or {}).get('complete') is True
        assigned=isinstance(faces,list) and all(face.get('person_id') for face in faces)
        verified[sample]=detected and (recognized or assigned)
    count=sum(verified.values())
    status='complete' if members and count==len(members) else 'incomplete' if members else 'unknown'
    return {'status':status,'complete':status=='complete' if members else None,
            'retained_frames':len(members),'completed_frames':count,'remaining_frames':len(members)-count,
            'basis':'source_current_native_detection_recognition_receipts',
            'completion_means':'Detection and recognition processing; not a guarantee that every face has a name.'}


def for_video(item: dict) -> dict:
    """Use only receipts matching this API result's current source and binding."""
    frames=item.get('native_frames') or []
    if any(frame.get('metadata',{}).get('source_sha256')!=item.get('source_sha256') for frame in frames):
        return {**processing_status([],[]),'reason':'frame_source_unverified'}
    receipts=[]
    for linked in item.get('linked_keyframes') or []:
        row=linked.get('source_record') or {};evidence=row.get('evidence') or {}
        if (row.get('asset')==item.get('asset') and row.get('source_version')==item.get('source_version')
                and row.get('sample_id')==linked.get('sample_id')
                and evidence.get('source_sha256')==item.get('source_sha256')
                and evidence.get('binding_digest')==item.get('binding_digest')):
            receipts.append(row)
    return processing_status(frames,receipts)
