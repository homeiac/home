"""Crash/authority/native-ACK composition over real PG and native SQLite outbox."""
from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import unittest

from test_pg_index import PostgresTests
from postgres_indexer import apply_event


class NativeQueue:
    def __init__(self,path):self.path=path
    @contextmanager
    def transaction(self):
        with sqlite3.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE');yield db


class NativeComposition(PostgresTests):
    def setUp(self):
        super().setUp()
        self.runtime=self.work/'runtime';self.runtime.mkdir()
        self.native_row=('b','version','profile','attempt',self.output,str(self.manifest),'descriptor',1234.)
        with sqlite3.connect(self.runtime/'queue.sqlite3') as db:
            db.execute('CREATE TABLE temporal_index_outbox(event PRIMARY KEY,state,revision,asset,source_version,profile,attempt,output_sha256,descriptor,descriptor_sha256,accepted_at)')
            db.execute('CREATE TABLE temporal_index_retries(event PRIMARY KEY)')
            db.execute('INSERT INTO temporal_index_outbox VALUES(?,?,?,?,?,?,?,?,?,?,?)',('event','pending',None,*self.native_row))
        def row(db,event):
            return db.execute('SELECT asset,source_version,profile,attempt,output_sha256,descriptor,descriptor_sha256,accepted_at FROM temporal_index_outbox WHERE event=?',(event,)).fetchone()
        d={'event':'event','item':{'manifest':str(self.manifest)},'files':{str(self.manifest.resolve()):self.output},'delta':str(self.delta)}
        self.native=SimpleNamespace(Queue=NativeQueue,native_event=row,validate_descriptor=lambda path:(d,'descriptor',{}),unchanged=lambda *a:None)
        self.owner=SimpleNamespace(context={'current_version':lambda asset:'version'})
    def apply(self,**kw):return apply_event(self.pg,self.runtime,self.native,self.owner,'event',self.native_row,**kw)
    def state(self):
        with sqlite3.connect(self.runtime/'queue.sqlite3') as db:return db.execute('SELECT state,revision FROM temporal_index_outbox').fetchone()
    def test_native_ack_only_after_confirmed_pg_commit(self):
        self.apply();self.assertEqual(self.state(),('indexed','postgres:event'))
        self.assertEqual(self.pg.query_asset('b')['observations'],1)
        self.assertTrue(self.pg.event('event')['confirmed'])
    def test_commit_before_ack_crash_recovers_exactly_once(self):
        def crash(point):
            if point=='after_pg_commit':raise InterruptedError('crash')
        with self.assertRaises(InterruptedError):self.apply(fault=crash)
        self.assertEqual(self.state()[0],'pending');self.assertIsNone(self.pg.query_asset('b')['partition'])
        self.apply();self.assertEqual(self.state()[0],'indexed');self.assertEqual(self.pg.query_asset('b')['observations'],1)
    def test_confirm_before_native_ack_crash_recovers_exactly_once(self):
        def crash(point):
            if point=='after_pg_confirm':raise InterruptedError('crash')
        with self.assertRaises(InterruptedError):self.apply(fault=crash)
        self.assertEqual(self.state()[0],'pending');self.assertIsNotNone(self.pg.query_asset('b')['partition'])
        self.apply();self.assertEqual(self.state()[0],'indexed');self.assertEqual(self.pg.query_asset('b')['observations'],1)
    def test_source_changed_during_pg_write_never_exposes_partition(self):
        def change(point):
            if point=='after_pg_commit':self.owner.context['current_version']=lambda asset:'replacement'
        with self.assertRaisesRegex(ValueError,'current_access'):self.apply(fault=change)
        self.assertEqual(self.state()[0],'pending');self.assertIsNone(self.pg.query_asset('b')['partition'])
    def test_native_attempt_replaced_during_write_never_exposes_partition(self):
        def change(point):
            if point=='after_pg_commit':
                with sqlite3.connect(self.runtime/'queue.sqlite3') as db:db.execute("UPDATE temporal_index_outbox SET attempt='other'")
        with self.assertRaisesRegex(ValueError,'native_changed'):self.apply(fault=change)
        self.assertIsNone(self.pg.query_asset('b')['partition']);self.assertEqual(self.state()[0],'pending')
    def test_stopped_owner_does_not_publish(self):
        def stopped():raise InterruptedError('stopped')
        with self.assertRaises(InterruptedError):self.apply(check=stopped)
        self.assertIsNone(self.pg.event('event'))
    def test_baseline_file_not_needed_by_incremental_work(self):
        self.base.unlink();self.apply();self.assertEqual(self.state()[0],'indexed')
    def test_descriptor_event_mismatch_never_reaches_pg(self):
        self.native.validate_descriptor=lambda path:({'event':'foreign'},'descriptor',{})
        with self.assertRaisesRegex(ValueError,'descriptor_binding'):self.apply()
        self.assertIsNone(self.pg.event('event'))


if __name__=='__main__':unittest.main()

class DirectPostgresComposition(NativeComposition):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        import psycopg
        cls.pg=__import__('pg_index').Postgres(connection_factory=lambda:psycopg.connect(host=str(cls.root),user='postgres',dbname='postgres',autocommit=True))
