"""Upgrade the exact preceding saved payload format without rereading media.

Input hashes and immutable source bindings are retained. The normal API still
requires an exact current input match before serving an upgraded revision.
"""
import copy
from datetime import datetime, timezone
import json
from uuid import uuid4

from . import publications
from .identity_narrative import actor_narrative, video_narrative
from .reader import narrative_text

FROM_COMPOSER='source-identity-summary-v1-08f43a03b991edd4a1d60a59a082699a19e524d89a312935471fb83f0d5af26b'


def upgrade_payload(payload: dict) -> dict:
    """Preserve all evidence; update only whole/chunk narrative projections."""
    result=copy.deepcopy(payload)
    resolved=result['identity_resolved']
    resolved['narrative']=actor_narrative(resolved)
    for clip in result['clips']:
        scope=clip['identity_resolved'];scope['narrative']=actor_narrative(scope)
    summary=result['consolidated_summary']
    resolved['narrative']=video_narrative(resolved,result['clips'],summary['faces']['named_people'])
    result['summary']=narrative_text(resolved,summary['location']['record'],
        summary['faces']['named_people'],result['user_context'],result['summary'])
    summary['narrative']=result['summary']
    return result


def save(db, row: tuple) -> str:
    """Insert once; reject corruption or a conflicting concurrent publisher."""
    asset,inputs,source,binding,run,receipt,payload,old_sha=row
    if publications.digest(payload)!=old_sha:raise ValueError('upgrade_source_digest_mismatch')
    updated=upgrade_payload(payload);sha=publications.digest(updated)
    key=(asset,publications.COMPOSER_VERSION,inputs)
    added=db.execute('''INSERT INTO video_summary_publications.revisions
        (asset,composer_version,input_sha256,source_sha256,binding_digest,run,summary_receipt_sha256,payload,payload_sha256)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s) ON CONFLICT DO NOTHING RETURNING input_sha256''',
        (*key,source,binding,run,receipt,publications.encoded(updated),sha)).fetchone()
    stored=publications._read_revision(db,key)
    if stored is None or stored[1]!=sha or publications.digest(stored[0])!=sha:
        raise ValueError('upgrade_publication_conflict')
    return 'published' if added else 'reused'


def main() -> None:
    """Run a bounded-memory upgrade using the existing INSERT-only publisher."""
    from .publisher import writer
    started=datetime.now(timezone.utc).isoformat();counts={'published':0,'reused':0};last=('','')
    with writer() as db:
        while True:
            rows=db.execute('''SELECT asset,input_sha256,source_sha256,binding_digest,run,
                summary_receipt_sha256,payload,payload_sha256 FROM video_summary_publications.revisions
                WHERE composer_version=%s AND (asset,input_sha256)>(%s,%s)
                ORDER BY asset,input_sha256 LIMIT 10''',(FROM_COMPOSER,*last)).fetchall()
            if not rows:break
            for row in rows:counts[save(db,row)]+=1
            last=rows[-1][:2]
            print(json.dumps({'event':'narrative_upgrade_progress','counts':counts}),flush=True)
        report={'scope':'named_action_narrative_upgrade','from_composer':FROM_COMPOSER,
            'composer_version':publications.COMPOSER_VERSION,'counts':counts,
            'started_at':started,'finished_at':datetime.now(timezone.utc).isoformat(),
            'coverage':'Saved revisions upgraded; normal reads independently require exact current inputs.'}
        db.execute('INSERT INTO video_summary_publications.runs(run,report) VALUES (%s,%s::jsonb)',
                   (str(uuid4()),json.dumps(report)))
    print(json.dumps({'event':'narrative_upgrade_finished',**report}),flush=True)


if __name__=='__main__':main()
