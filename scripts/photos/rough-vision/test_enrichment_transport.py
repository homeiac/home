"""Delayed/misrouted replies cannot be consumed as a later operation's result."""
import subprocess
import sys
import threading
import contextlib
import json
from pathlib import Path
import tempfile
from types import ModuleType,SimpleNamespace
import unittest
from unittest.mock import patch
from enrichment_client import Client


class Transport(unittest.TestCase):
    def client(self, source):
        client=Client.__new__(Client);client.lock=threading.Lock();client.usable=True;client.response_timeout=.1
        client.process=subprocess.Popen([sys.executable,'-u','-c',source],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
        self.addCleanup(lambda: client.__exit__(None,None,None) if client.process.poll() is None else None)
        return client

    def test_late_response_invalidates_session(self):
        client=self.client('import sys,time,json\nr=json.loads(sys.stdin.readline());time.sleep(1);print(json.dumps({"ok":True,"request_id":r["request_id"],"result":"old"}),flush=True)')
        with self.assertRaises(TimeoutError):client.call('save_saved',operation_id='same-operation')
        self.assertFalse(client.usable)
        with self.assertRaisesRegex(RuntimeError,'session_invalid'):client.call('read',operation_id='different-operation')
        self.assertIsNotNone(client.process.poll())

    def test_wrong_response_id_invalidates_session(self):
        client=self.client('import sys,json\nsys.stdin.readline();print(json.dumps({"ok":True,"request_id":"wrong","result":"old"}),flush=True)')
        with self.assertRaisesRegex(RuntimeError,'correlation'):client.call('read',operation_id='id')
        self.assertFalse(client.usable)

    def test_partial_response_still_has_deadline(self):
        client=self.client('import sys,time\nsys.stdin.readline();sys.stdout.write("{");sys.stdout.flush();time.sleep(1)')
        with self.assertRaises(TimeoutError):client.call('read',operation_id='id')
        self.assertFalse(client.usable)

    def test_valid_correlated_response(self):
        client=self.client('import sys,json\nr=json.loads(sys.stdin.readline());print(json.dumps({"ok":True,"request_id":r["request_id"],"result":"saved"}),flush=True)')
        self.assertEqual(client.call('read',operation_id='id')['result'],'saved')
        client.__exit__(None,None,None)

    def test_operation_is_retained_before_unknown_reply(self):
        from publish_enrichment_stages import publish
        telemetry=ModuleType('opentelemetry');telemetry.propagate=SimpleNamespace(inject=lambda _:None)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules,{'opentelemetry':telemetry}):
            root=Path(tmp);(root/'stage-request.json').write_text(json.dumps({'generic_run':'generic'}))
            (root/'projection.json').write_text(json.dumps({'asset':'video'}))
            def fail(*args,**kwargs):
                self.assertEqual(json.loads((root/'publication-operation.json').read_text())['operation_id'],kwargs['operation_id'])
                raise TimeoutError('unknown_commit')
            with self.assertRaises(TimeoutError):
                publish(root,{},SimpleNamespace(span=lambda _:contextlib.nullcontext()),SimpleNamespace(call=fail))
            self.assertFalse((root/'server-receipt.json').exists())


if __name__=='__main__':unittest.main()
