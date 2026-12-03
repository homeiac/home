"""A missing marker alone cannot turn an uncertain launch into a proven failure."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from recover_uninitialized_legacy import validate_launch,bookkeeping_pins,GUEST,RESET


class Preinitialization(unittest.TestCase):
    def setUp(self):
        self.identity={'initialized':False}
        self.install={'launched':False,'controller_kind':'native_child','request_sha256':'request','prepared_sha256':'prepared','base':'base','release':'release','files':{'dispatch.py':'script'}}
        self.status={'phase':'held','error':'TransportError','detail':'ssh_exit_255','controller_pid':42}
        self.intent={'schema':'video-child-intent-v1','request_sha256':'request','invocation':'invocation','installed':{k:self.install[k] for k in ('base','release','files')}}
        self.exit={'request_sha256':'request','intent_sha256':'intent','invocation':'invocation','error':'TransportError','exit':1,'owned_lock':True,'script_sha256':'script','process':{'pid':42}}
    def verify(self,identity=None,install=None,status=None,intent=None,exit=None):
        validate_launch(identity or self.identity,install or self.install,status or self.status,intent or self.intent,exit or self.exit,request_pin='request',prepared_pin='prepared',intent_pin='intent')
    def test_only_exact_failed_uninitialized_controller(self):
        self.verify()
        for change in ({'initialized':True},{'launch_intent':1},{'started':1}):
            with self.subTest(change=change),self.assertRaises(ValueError):self.verify(identity=self.identity|change)
        for change in ({'exit':0},{'exit':None},{'owned_lock':False},{'request_sha256':'other'},
                       {'intent_sha256':'other'},{'script_sha256':'other'},{'invocation':'other'},{'process':{'pid':99}}):
            with self.subTest(change=change),self.assertRaises(ValueError):self.verify(exit=self.exit|change)
        with self.assertRaises(ValueError):self.verify(install=self.install|{'launched':True})
        with self.assertRaises(ValueError):self.verify(status=self.status|{'detail':'unknown'})
        with self.assertRaises(ValueError):self.verify(intent=self.intent|{'installed':{}})
    def test_observers_compile_without_any_vm_mutation_command(self):
        compile(GUEST,'guest-observer','exec');compile(RESET,'reset-receipt-observer','exec')
    def test_session_only_is_pinned_but_any_body_or_unknown_descriptor_holds(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);self.assertEqual(bookkeeping_pins(root),{})
            session=root/'session.json';session.write_text(json.dumps({key:None for key in ('output_kind','peers','requested','resources','run_id','stages','topology','version','workload')}))
            self.assertEqual(list(bookkeeping_pins(root)),[str(session)])
            frame=root/'frame.jpg';frame.write_bytes(b'retained')
            with self.assertRaisesRegex(ValueError,'retained_body'):bookkeeping_pins(root)
            frame.unlink();session.write_text('{"observations":[]}')
            with self.assertRaisesRegex(ValueError,'unrecognized_session'):bookkeeping_pins(root)


if __name__=='__main__':unittest.main()
