"""Actual SQLite writer concurrency regression for the native selection block."""
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from selection_patch import OLD, NEW, patch


class Selection(unittest.TestCase):
    def exercise(self, code):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / 'queue.sqlite3'
            with closing(sqlite3.connect(path)) as db:
                db.executescript("CREATE TABLE temporal_index_outbox(event,state,accepted_at);CREATE TABLE temporal_index_retries(event,next_try);CREATE TABLE claims(value);INSERT INTO temporal_index_outbox VALUES('one','pending',0);")
            class Queue:
                @contextmanager
                def transaction(self):
                    with closing(sqlite3.connect(path)) as db:
                        db.execute('BEGIN IMMEDIATE'); yield db; db.commit()
            q = Queue(); q.path = path
            writes = []
            def native_event(_db, event):
                try:
                    with closing(sqlite3.connect(path, timeout=.01)) as writer:
                        writer.execute('INSERT INTO claims VALUES(?)', (event,))
                        writer.commit()
                    writes.append(True)
                except sqlite3.OperationalError:
                    writes.append(False)
                raise ValueError('unavailable_candidate')
            scope = dict(q=q, closing=closing, sqlite3=sqlite3, time=time,
                         install=lambda db: None, head=lambda db: 'revision', native_event=native_event)
            exec('def select():\n' + code + '    return parent,work\n', scope)
            self.assertEqual(scope['select'](), ('revision', None))
            return writes

    def test_candidate_validation_does_not_reserve_the_writer(self):
        self.assertEqual(self.exercise(OLD), [False])
        self.assertEqual(self.exercise(NEW), [True])

    def test_other_source_and_final_cas_are_untouched(self):
        suffix = '    final_native_cas_is_unchanged()\n'
        self.assertEqual(patch('prefix\n' + OLD + suffix), 'prefix\n' + NEW + suffix)
        for source in ('different code', OLD + OLD):
            with self.assertRaises(ValueError): patch(source)


if __name__ == '__main__': unittest.main()
