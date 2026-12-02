"""Remove the index candidate scan's unnecessary queue writer reservation.

The native final revision/acceptance transaction is not changed. Bootstrap
installs schema before apply_one; candidates are revalidated inside final CAS.
"""

OLD = '''    with q.transaction() as db:
        install(db);parent=head(db)
        rows=db.execute("SELECT o.event FROM temporal_index_outbox o LEFT JOIN temporal_index_retries r ON r.event=o.event WHERE o.state='pending' AND (r.next_try IS NULL OR r.next_try<=?) ORDER BY o.accepted_at,o.event",(time.time(),)).fetchall()
        work=None
        for (event,) in rows:
            try:work=(event,native_event(db,event));break
            except ValueError:continue  # unreaped/obsolete sources do not block unrelated work
'''

NEW = OLD.replace('with q.transaction() as db:',
    "with closing(sqlite3.connect(q.path.as_uri()+'?mode=ro',uri=True)) as db:")
NEW = NEW.replace('install(db);parent=head(db)', 'parent=head(db)')


def patch(source: str) -> str:
    """Fail closed on any unexpected selected native implementation."""
    if source.count(OLD) != 1:
        raise ValueError('native_index_selection_changed')
    return source.replace(OLD, NEW, 1)
