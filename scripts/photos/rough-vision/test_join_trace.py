"""Actual SDK parent propagation into a video summary task; no network/model call."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import rollout_store as store
from rollout_telemetry import Telemetry

class JoinTrace(unittest.TestCase):
    def test_background_sql_does_not_create_unrelated_root_trace(self):
        with tempfile.TemporaryDirectory() as folder:
            clock=Telemetry(Path(folder),'fixture','cpu')
            with patch.object(store,'CLOCK',clock):
                with store.span('database.statement'):pass
                with store.span('coordinator.video_join_scan'):
                    with store.span('database.statement'):pass
            with sqlite3.connect(clock.journal.path) as db:
                names=[r[0] for r in db.execute('SELECT name FROM spans ORDER BY name')]
            self.assertEqual(names,['coordinator.video_join_scan','database.statement'])
    def test_summary_admission_continues_source_trace_without_mutating_input(self):
        with tempfile.TemporaryDirectory() as folder:
            clock=Telemetry(Path(folder),'fixture','cpu');calls=[]
            class Database:
                def execute(self,query,params):calls.append(params)
            with clock.span('source.prepare'):
                original=clock.carrier()
            payload={'input':'immutable-input','input_sha256':'sha','trace_context':original}
            with patch.object(store,'CLOCK',clock):store.task(Database(),'p','a','video','video-actors000',payload)
            saved=json.loads(calls[0][5]);self.assertEqual(payload['trace_context'],original)
            self.assertNotEqual(saved['trace_context']['traceparent'],original['traceparent'])
            self.assertEqual(saved['trace_context']['traceparent'].split('-')[1],original['traceparent'].split('-')[1])
            with sqlite3.connect(clock.journal.path) as db:
                rows=db.execute('SELECT packet FROM spans WHERE name=?',('coordinator.video_summary_admission',)).fetchall()
            self.assertEqual(len(rows),1)
            span=json.loads(rows[0][0])['resourceSpans'][0]['scopeSpans'][0]['spans'][0]
            self.assertEqual(span['parentSpanId'],original['traceparent'].split('-')[2])
            self.assertEqual(span['spanId'],saved['trace_context']['traceparent'].split('-')[2])

if __name__=='__main__':unittest.main()
