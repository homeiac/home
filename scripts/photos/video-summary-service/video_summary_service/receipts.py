"""Read bounded-freshness copies of host-only receipts, never query-time host access."""
import os


def connection():
    """Use only the dedicated reader's libpq service and secret-mounted passfile."""
    import psycopg
    return psycopg.connect(service='photo_pipeline', connect_timeout=10, autocommit=True,
                           options='-c default_transaction_read_only=on -c statement_timeout=20000')


def preparation_bytes(path: str, digest: str) -> bytes:
    """Return an exact registered packet only while its source check is fresh."""
    with connection() as db:
        row = db.execute('''SELECT raw FROM video_summary_receipts.preparations
            WHERE path=%s AND sha256=%s AND checked_at>now()-interval '15 minutes' ''',
            (path, digest)).fetchone()
    if not row or row[0] is None:
        raise FileNotFoundError('saved_packet_unavailable')
    return bytes(row[0])


def photos(profile: str) -> dict:
    """Fail closed when the exact campaign has no recent successful source read."""
    with connection() as db:
        row = db.execute('''SELECT payload FROM video_summary_receipts.photos
            WHERE profile=%s AND checked_at>now()-interval '15 minutes' ''', (profile,)).fetchone()
    if not row or row[0] is None:
        raise ValueError('photo_receipts_unavailable')
    return row[0]


def enabled() -> bool:
    """Keep the installed Unix-socket reader's file behavior as the default."""
    return os.environ.get('VIDEO_SUMMARY_RECEIPTS') == 'postgres'
