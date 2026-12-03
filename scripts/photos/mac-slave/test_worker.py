"""Boundary tests for the optional executor; no household or network actions."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).parent


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + '.py'))
    result = importlib.util.module_from_spec(spec); spec.loader.exec_module(result)
    return result


w = module('worker'); s = module('server')


class Boundaries(unittest.TestCase):
    def test_receipt_replay_cannot_rewrite_or_replace_completed_evidence(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'completed.json';value={'request_sha256':'a'*64,'cleanup':{'all_reaped':True}}
            with patch.object(s,'save',side_effect=w.save) as save:
                self.assertTrue(s.retain(path,value))
                identity=path.stat().st_mtime_ns
                self.assertFalse(s.retain(path,value))
                self.assertEqual(save.call_count,1)
                self.assertEqual(path.stat().st_mtime_ns,identity)
                with self.assertRaisesRegex(ValueError,'worker_receipt_replay_changed'):
                    s.retain(path,{**value,'request_sha256':'b'*64})
                self.assertEqual(w.read(path),value)

    def test_direct_copy_sends_media_only_over_source_connection(self):
        import io
        payload=b'piglet bytes';plan={'source_version':'["/external/gphotos/video.mp4"]','source_bytes':len(payload),'source_sha256':w.hashlib.sha256(payload).hexdigest()}
        task={'enrollment_id':'a'*32,'plan_sha256':'b'*64,'plan':plan}
        answer={'authorized':True,'enrollment_id':task['enrollment_id'],'plan_sha256':task['plan_sha256'],'source_sha256':plan['source_sha256'],'source_bytes':len(payload)}
        class Child:
            def __init__(self,data):self.stdin=io.BytesIO();self.stdout=io.BytesIO(data)
            def wait(self):return 0
        access=Child((w.encoded(answer)+b'\n')*2);source=Child(payload)
        worker=object.__new__(w.Worker);worker.cfg={'source_ssh':['ssh','piglet']};worker.command=lambda *a:['ssh','coordinator',*a]
        output=io.BytesIO()
        with patch.object(w.subprocess,'Popen',side_effect=[access,source]) as launch:
            w.direct_copy(worker,task,output)
        self.assertEqual(output.getvalue(),payload)
        self.assertEqual(launch.call_args_list[1].args[0][:2],['ssh','piglet'])
        self.assertIn('--source-access',launch.call_args_list[0].args[0])
        self.assertNotIn('--fetch',str(launch.call_args_list))

    def test_direct_copy_rejects_wrong_authority_before_reading_media(self):
        import io
        class Child:
            def __init__(self,data):self.stdin=io.BytesIO();self.stdout=io.BytesIO(data)
            def wait(self):return 0
        task={'enrollment_id':'a'*32,'plan_sha256':'b'*64,'plan':{'source_version':'[]','source_bytes':1,'source_sha256':'c'*64}}
        worker=object.__new__(w.Worker);worker.cfg={'source_ssh':['ssh','piglet']};worker.command=lambda *a:['ssh','coordinator',*a]
        output=io.BytesIO()
        with patch.object(w.subprocess,'Popen',side_effect=[Child(b'{"authorized":false}\n'),Child(b'x')]),self.assertRaisesRegex(ValueError,'direct_source_authority'):
            w.direct_copy(worker,task,output)
        self.assertEqual(output.getvalue(),b'')

    def _server_offer(self, paused):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)/'mac-slave';root.mkdir()
            w.save(root/'config.json',{'native_release':{'path':name},'worker':'mac','backend':'mac/cpu','slots':18,'policy':{'retry_seconds':10}})
            w.save(root/'worker.json',{'worker':'mac','poll_id':'fresh','received':100})
            w.save(root.parent/'provider-config.json',{'policy':{'retry_seconds':10},'backends':{'gpu':{'offered_increment':2}}})
            w.save(root.parent/'status.json',{'phase':'running','observed':100,'snapshot':{'occupied_or_unknown':{'gpu':0}}})
            if paused:(root/'DRAIN').write_text('upgrade')
            offers=[];reconciled=[];scheduler=SimpleNamespace(_process_parent=lambda p:reconciled.append(p),_save=lambda:None,state={'admission_retry_at':0,'parents':[{'owned':True}]},snapshot=lambda:{'occupied_or_unknown':{'mac/cpu':0}},advance=lambda free:offers.append(free) or {})
            provider=SimpleNamespace(scheduler=scheduler,owner=SimpleNamespace(context={'policy_check':lambda:None}),close=lambda:None)
            with patch.object(s.sys,'argv',['server','--root',str(root)]),patch.object(s,'provider_type',return_value=lambda cfg:provider),patch.object(s,'save',side_effect=w.save),patch.object(s.signal,'signal'),patch.object(s.time,'time',return_value=100),patch.object(s.time,'sleep',side_effect=KeyboardInterrupt),self.assertRaises(KeyboardInterrupt):
                s.main()
            self.assertEqual(offers,[] if paused else [{'mac/cpu':18}])
            self.assertEqual(reconciled,[{'owned':True}] if paused else [])
            self.assertEqual(scheduler.dispatch_disabled,['mac/cpu'] if paused else [])
            self.assertEqual(scheduler.state['admission_retry_at'],0)
    def test_server_free_slots_do_not_suppress_fresh_mac_offer(self):
        self._server_offer(False)

    def test_drain_disables_recycled_slots_while_reconciling_children(self):
        self._server_offer(True)

    def test_fetch_cli_has_same_dependencies_as_server_service(self):
        import shlex
        worker=object.__new__(w.Worker);worker.ssh=['ssh','host']
        worker.cfg={'server_python':'/usr/bin/python3','server_script':'/bundle/server.py',
                    'server_root':'/state','server_environment':{'PYTHONPATH':'/qualified/site'}}
        argv=shlex.split(worker.command('--fetch','a'*32)[-1])
        self.assertEqual(argv[:3],['/usr/bin/env','PYTHONPATH=/qualified/site','/usr/bin/python3'])
        self.assertEqual(argv[-2:],['--fetch','a'*32])
    def test_offline_worker_offers_no_new_slots_and_owned_slots_stay_counted(self):
        cfg = {'worker': 'mac-one', 'slots': 18}
        worker = {'worker': 'mac-one', 'poll_id': 'poll-one'}
        self.assertEqual(s.free_slots(cfg, worker, 7, None), 11)
        self.assertEqual(s.free_slots(cfg, worker, 7, None, paused=True), 0)
        self.assertEqual(s.free_slots(cfg, worker, 7, 'poll-one'), 0)
        self.assertEqual(s.free_slots(cfg, {'worker': 'other', 'poll_id': 'new'}, 7, None), 0)
        self.assertEqual(s.free_slots(cfg, {}, 7, 110), 0)
        self.assertEqual(s.free_slots(cfg, worker, 20, 110), 0)
    def test_authority_rejects_expiry_future_and_cross_request(self):
        task = {'request_sha256': 'a', 'request': {'chunk_claim': {'deadline': 150}},
                'authority': {'authorized': True, 'request_sha256': 'a', 'observed': 100, 'deadline': 140}}
        w.authorized(task, 110)
        w.authorized(task, 131)
        for now in (99, 140, 151):
            with self.subTest(now=now), self.assertRaises(InterruptedError): w.authorized(task, now)
        task['authority']['request_sha256'] = 'b'
        with self.assertRaises(InterruptedError): w.authorized(task, 110)

    def test_no_process_absence_from_failed_or_empty_inventory(self):
        from subprocess import CompletedProcess, CalledProcessError
        for pid in (None, 0, -1, True):
            with self.assertRaises(ValueError): w.group_absent(pid)
        for out, err in (('', ''), ('1 1\n', 'denied')):
            with patch.object(w.subprocess, 'run', return_value=CompletedProcess([], 0, out, err)):
                with self.assertRaises(RuntimeError): w.group_absent(100)
        with patch.object(w.subprocess, 'run', side_effect=CalledProcessError(1, [])):
            with self.assertRaises(CalledProcessError): w.group_absent(100)
        with patch.object(w.subprocess, 'run', return_value=CompletedProcess([], 0, '1 1\n101 100\n', '')):
            self.assertFalse(w.group_absent(100))

    def test_renewed_deadline_is_not_clamped_to_original_request(self):
        task = {'request_sha256': 'a', 'request': {'chunk_claim': {'deadline': 100}},
                'authority': {'authorized': True, 'request_sha256': 'a', 'observed': 120, 'deadline': 200}}
        w.authorized(task, 130)
        task['authority']['authorized'] = False
        with self.assertRaises(InterruptedError): w.authorized(task, 130)

    def test_linux_kernel_group_zero_does_not_block_positive_reap(self):
        from subprocess import CompletedProcess
        for output, absent in [('1 1\n2 0\n', True), ('1 1\n2 0\n105 100\n', False),
                               ('', False), ('1 -1\n', False), ('invalid\n', False)]:
            with self.subTest(output=output), patch.object(s.subprocess, 'run', return_value=CompletedProcess([], 0, output, '')):
                self.assertEqual(s.linux_group_absent(100), absent)

    def test_lost_pid_ack_never_claims_cleanup(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name); w.save(folder / 'process.json', {'pid': None})
            worker = object.__new__(w.Worker)
            self.assertIsNone(worker.finish(folder))
            self.assertFalse((folder / 'completed.json').exists())
            self.assertFalse((folder / 'failed.json').exists())

    def test_failed_return_is_reported_to_owner_with_positive_reap(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name); w.save(folder / 'process.json', {'pid': 123, 'started': 100})
            w.save(folder / 'task.json', {'request_sha256': 'a' * 64})
            worker = object.__new__(w.Worker); worker.children = {}
            with patch.object(w, 'group_absent', return_value=True): result = worker.finish(folder)
            self.assertTrue(result['verified_no_return'])
            self.assertEqual(result['cleanup']['pid'], 123)
            self.assertEqual(w.read(folder / 'failed.json'), result)

    def test_operation_path_is_not_user_path(self):
        self.assertEqual(s.identity('a' * 32), 'a' * 32)
        for value in ('../etc', '/tmp/test', '', 123, 'b' * 33):
            with self.subTest(value=value), self.assertRaises(ValueError): s.identity(value)

    def test_worker_exchange_preserves_task_and_rejects_wrong_completion(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); (root / 'mail').mkdir()
            w.save(root / 'config.json', {'worker': 'mac-one'})
            folder = root / 'mail' / ('a' * 32); folder.mkdir()
            task = {'kind': 'chunk', 'operation_id': 'a' * 32, 'request_sha256': 'b' * 64}
            w.save(folder / 'task.json', task)
            w.save(folder / 'authority.json', {'observed': 100})
            packet = {'worker': 'mac-one', 'observed': 100, 'running': [], 'completions': [], 'caches': []}
            with patch.object(s.time, 'time', return_value=100), patch.object(s, 'save', side_effect=w.save):
                result = s.poll(root, packet)
                self.assertEqual(result['tasks'][0]['request_sha256'], 'b' * 64)
                packet['completions'] = [{'operation_id': 'a' * 32, 'request_sha256': 'c' * 64}]
                with self.assertRaises(ValueError): s.poll(root, packet)
                self.assertFalse((folder / 'completed.json').exists())
                self.assertEqual(w.read(folder / 'task.json'), task)

    def test_cache_receipt_cannot_substitute_another_plan(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); folder = root / 'mail' / ('cache-' + 'a' * 32); folder.mkdir(parents=True)
            w.save(root / 'config.json', {'worker': 'mac-one'})
            w.save(folder / 'task.json', {'plan': 'original'})
            packet = {'worker': 'mac-one', 'observed': 100, 'running': [], 'completions': [],
                      'caches': [{'enrollment_id': 'a' * 32, 'task_sha256': 'wrong'}]}
            with patch.object(s.time, 'time', return_value=100), self.assertRaises(ValueError): s.poll(root, packet)
            self.assertFalse((folder / 'ready.json').exists())

    def test_fetch_uses_server_assignment_and_checks_content(self):
        with tempfile.TemporaryDirectory() as name:
            worker = object.__new__(w.Worker); worker.cache = Path(name)
            worker.cfg = {'transfer_timeout': 5}; worker.command = lambda *a: ['fixed-command', *a]
            payload = b'actual source'
            digest = w.hashlib.sha256(payload).hexdigest()
            task = {'path': str(Path(name) / digest), 'enrollment_id': 'a' * 32,
                    'plan': {'source_sha256': digest, 'source_bytes': len(payload)}}
            def copy(command, stdout, **kwargs): stdout.write(payload)
            with patch.object(w.subprocess, 'run', side_effect=copy):
                self.assertEqual(worker.fetch(task)['source_sha256'], digest)
            (Path(name) / digest).write_bytes(b'corrupted')
            with self.assertRaises(ValueError): worker.fetch(task)


if __name__ == '__main__': unittest.main()
