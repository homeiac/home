"""Exact held-event and immutable-file boundaries, without network or workers."""
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from restore_archive import verify_files,retry_event

class ArchiveTests(unittest.TestCase):
    def test_content_and_path_fences(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve();p=root/'frame.jpg';p.write_bytes(b'jpeg')
            v={'catalog':{'runtime':str(root)},'files':{str(p):{'bytes':4,'sha256':hashlib.sha256(b'jpeg').hexdigest()}}}
            verify_files(v)
            p.write_bytes(b'fake')
            with self.assertRaisesRegex(ValueError,'content'):verify_files(v)
            v['catalog']['runtime']=str(root/'other')
            with self.assertRaisesRegex(ValueError,'scope'):verify_files(v)

    def test_only_pinned_missing_file_hold_is_retried(self):
        db=sqlite3.connect(':memory:')
        db.executescript('CREATE TABLE temporal_index_outbox(event,state,descriptor,descriptor_sha256); CREATE TABLE temporal_index_holds(event,reason); CREATE TABLE temporal_index_retries(event);')
        row={'event':'event','descriptor':'/descriptor','sha256':'pin'}
        db.execute('INSERT INTO temporal_index_outbox VALUES(?,?,?,?)',('event','held','/descriptor','pin'))
        db.execute('INSERT INTO temporal_index_holds VALUES(?,?)',('event','ValueError:tamper'))
        self.assertFalse(retry_event(db,row))
        db.execute("UPDATE temporal_index_holds SET reason='FileNotFoundError:missing'")
        self.assertFalse(retry_event(db,{**row,'sha256':'different'}))
        self.assertTrue(retry_event(db,row));self.assertFalse(retry_event(db,row))
        self.assertEqual(db.execute('SELECT state FROM temporal_index_outbox').fetchone(),('pending',))

if __name__=='__main__':unittest.main()
