"""Counterexamples for cross-host fencing and drained-backend refills."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

import activate_destination as activate
import freeze_source as freeze
from local_transport import configure

class MigrationTests(unittest.TestCase):
    def test_local_probe_keeps_other_hosts_remote(self):
        class T:
            def __init__(self,target):self.target=target;self.ssh=['ssh','host']
        targets=types.SimpleNamespace(PUMPED_PIGLET='piglet')
        configure(T,targets,hostname='pumped-piglet',uid=0,proxmox=True)
        self.assertEqual(['/bin/sh','-c'],T('piglet').ssh)
        self.assertEqual(['ssh','host'],T('chief').ssh)
        configure(T,targets,hostname='pumped-piglet',uid=0,proxmox=True)
        self.assertEqual(['/bin/sh','-c'],T('piglet').ssh)

    def test_local_route_requires_exact_privileged_physical_host(self):
        for host,uid,proxmox in [('k3s-vm-pumped-piglet-gpu',0,True),('pumped-piglet',1001,True),('pumped-piglet',0,False)]:
            class T:
                def __init__(self,target):self.target=target;self.ssh=['ssh','host']
            configure(T,types.SimpleNamespace(PUMPED_PIGLET='piglet'),hostname=host,uid=uid,proxmox=proxmox)
            self.assertEqual(['ssh','host'],T('piglet').ssh)
    def test_missing_exit_and_live_group_block_closure(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);base=root/'operation';child=base/'fleet-control/children/invocation';child.mkdir(parents=True)
            (base/'operation.json').write_text(json.dumps({'invocations':[{'id':'invocation'}]}))
            self.assertEqual(1,len(freeze.closure(root,set())[1]))
            (child/'exit.json').write_text(json.dumps({'invocation':'invocation','process':{'pid':123},'exit':0}))
            self.assertEqual(1,len(freeze.closure(root,{123})[1]))
            receipts,pending=freeze.closure(root,set())
            self.assertEqual([],pending);self.assertEqual(1,len(receipts))
            self.assertEqual(freeze.digest(child/'exit.json'),receipts[str(child/'exit.json')])

    def test_wrong_invocation_is_not_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);base=root/'operation';child=base/'fleet-control/children/invocation';child.mkdir(parents=True)
            (base/'operation.json').write_text(json.dumps({'invocations':[{'id':'invocation'}]}))
            (child/'exit.json').write_text(json.dumps({'invocation':'other','process':{'pid':123}}))
            with self.assertRaisesRegex(ValueError,'binding'):freeze.closure(root,set())

    def test_reclaimed_still_slot_cannot_refill(self):
        # Execute the real installed scheduler method; callbacks expose attempted refill.
        path=Path('/private/tmp/video-piglet-runtime/native/photo_geometry/chunk_schedule.py')
        raw=path.read_text();tree=ast.parse(activate.dispatch_source(raw))
        klass=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Scheduler')
        method=next(n for n in klass.body if isinstance(n,ast.FunctionDef) and n.name=='advance')
        env={'detached':lambda x:x,'uuid':types.SimpleNamespace(uuid4=lambda:types.SimpleNamespace(hex='new'))}
        exec(compile(ast.Module(body=[method],type_ignores=[]),str(path),'exec'),env)
        calls=[];backend='still-fawn-host/cpu'
        parent={'state':'active','children':[],'caches':{},'enrollment':{'plan':{'intervals':[1]}}}
        snapshots=iter([{'occupied_or_unknown':{backend:1}},{'occupied_or_unknown':{backend:0}},{'occupied_or_unknown':{backend:0}}])
        fake=types.SimpleNamespace(closed=False,backends={backend:{}},policy={},dispatch_disabled=[backend],
             state={'parents':[parent],'admission_retry_at':0},snapshot=lambda:next(snapshots),
             _process_parent=lambda p:calls.append('reconciled'),_save=lambda:None,clock=lambda:100,
             cache=lambda *args: self.fail('disabled backend staged source'),
             _attempt=lambda *args:self.fail('disabled backend attempted dispatch'))
        env['advance'](fake,{backend:0})
        self.assertEqual(['reconciled'],calls)

    def test_scheduler_drift_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'drift'):activate.dispatch_source('unrecognized code')

    def test_retirement_requires_exact_source_exit_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);state=root/'control';(state/'relocation').mkdir(parents=True)
            op=root/'operations/abc';child=op/'fleet-control/children/i';child.mkdir(parents=True)
            (root/'schedule').mkdir();(root/'schedule/scheduler.json').write_text(json.dumps({'parents':[{'enrollment_id':'parent','caches':{activate.BACKEND:{'hold':True}}}]}))
            (op/'operation.json').write_text(json.dumps({'key':'cache:parent:'+activate.BACKEND,'operation':{'operation':'cache','runtime':{'backend':activate.BACKEND},'enrollment':{'enrollment_id':'parent'}},'invocations':[{'id':'i'}]}))
            (op/'operation-error.json').write_text(json.dumps({'type':'ValueError','reason':activate.ERROR}))
            (child/'exit.json').write_text('{}')
            with patch.object(activate,'S',state):
                with self.assertRaisesRegex(ValueError,'receipt_changed'):activate.retire_pretransport_failures(root,{'exit_receipts':{}})
                proof={'exit_receipts':{str(child/'exit.json'):activate.sha(child/'exit.json')}}
                result=activate.retire_pretransport_failures(root,proof)
                self.assertEqual(1,len(result));self.assertFalse(op.exists())
                self.assertTrue((root/'pretransport-failures/abc/operation-error.json').exists())
                self.assertEqual({},json.loads((root/'schedule/scheduler.json').read_bytes())['parents'][0]['caches'])

if __name__=='__main__':unittest.main()
