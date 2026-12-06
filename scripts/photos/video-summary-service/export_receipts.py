#!/usr/bin/env python3
"""Copy registered evidence to a narrow bridge; never change producer work or receipts."""
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
import psycopg
from psycopg.types.json import Jsonb
from video_summary_service.photos import completed_photos

LOGGER = logging.getLogger(__name__)


def main() -> None:
    """Refresh exact packet bytes and dashboard campaign receipts under a writer role."""
    os.environ.pop('VIDEO_SUMMARY_RECEIPTS', None)
    with psycopg.connect(service='receipt_publisher', connect_timeout=10) as db:
        db.execute("SET statement_timeout='30s'")
        command = subprocess.check_output(['systemctl','show','video-backfill-health.service','-p','ExecStart','--value'], text=True, timeout=10)
        paths = [Path(p) for p in command.split() if p.startswith('/') and p.endswith('/backfill-config.json')]
        if len(paths) != 1:
            raise ValueError('backfill_config_unavailable')
        profile = json.loads(paths[0].read_bytes())['profile']
        payload = completed_photos(profile)
        db.execute('''INSERT INTO video_summary_receipts.photos(profile,payload,checked_at)
            VALUES (%s,%s,now()) ON CONFLICT (profile) DO UPDATE
            SET payload=excluded.payload,checked_at=excluded.checked_at''', (profile,Jsonb(payload)))
        db.commit()
        # Keyset pages avoid a hash aggregate and detoasting unrelated task payloads.
        specs = set()
        cursor = ''
        while True:
            batch = db.execute("""SELECT id,payload->>'parent',payload->>'input_digest'
                FROM household_video_action_evaluation.rough_tasks
                WHERE id>%s AND kind='general_prepare' AND status='complete'
                ORDER BY id LIMIT 128""", (cursor,)).fetchall()
            db.commit()
            if not batch:
                break
            cursor = batch[-1][0]
            specs.update((path, digest) for _, path, digest in batch if path and digest)
        LOGGER.warning('Registered preparation receipts: %d', len(specs))
        prior = dict(((p, s), h) for p, s, h in db.execute(
            'SELECT path,sha256,content_sha256 FROM video_summary_receipts.preparations'))
        db.commit()
        copied = missing = 0
        ordered = sorted(specs)
        for start in range(0, len(ordered), 64):
            # Bounded pipeline avoids one network round trip for every receipt.
            with db.pipeline():
                for path, digest in ordered[start:start + 64]:
                    source = Path(path)
                    if not source.is_absolute() or not source.is_relative_to('/var/lib/household-video/coordinator-v1'):
                        continue
                    try:
                        raw = source.read_bytes()
                        content = hashlib.sha256(raw).hexdigest()
                    except OSError:
                        raw = content = None
                        missing += 1
                    if (path, digest) in prior and prior[path, digest] == content:
                        db.execute('UPDATE video_summary_receipts.preparations SET checked_at=now() WHERE path=%s AND sha256=%s', (path, digest))
                    else:
                        db.execute('''INSERT INTO video_summary_receipts.preparations(path,sha256,raw,content_sha256,checked_at)
                            VALUES (%s,%s,%s,%s,now()) ON CONFLICT (path,sha256) DO UPDATE
                            SET raw=excluded.raw,content_sha256=excluded.content_sha256,checked_at=excluded.checked_at''',
                            (path,digest,raw,content))
                        copied += 1
            db.commit()
        LOGGER.warning('Receipt refresh: %d registered, %d copied, %d missing, %d frame photos',
                       len(specs),copied,missing,len(payload['frame_photos']))


if __name__ == '__main__':
    main()
