"""Completed failures must not retain a catalog's worth of evidence packets."""
import unittest
import json
from contextlib import contextmanager
from unittest.mock import patch
import weakref
import psycopg

from video_summary_service import publisher


class PublisherMemoryTests(unittest.TestCase):
    def test_diagnostic_logging_does_not_retain_failed_capture(self):
        class Packet(dict):
            pass
        references=[]
        def inputs(asset):
            packet=Packet();references.append(weakref.ref(packet));return [packet]
        @contextmanager
        def writer():
            yield object()
        def fail(db,row):
            raise psycopg.errors.QueryCanceled('private')
        with patch.object(publisher.api,'query_inputs',new=inputs), \
             patch.object(publisher,'writer',new=writer), \
             patch.object(publisher.publications,'publish',new=fail), \
             self.assertLogs(publisher.LOGGER,level='WARNING'):
            for _ in publisher.outcomes([str(i) for i in range(10)],workers=1):
                self.assertTrue(all(ref() is None for ref in references))

    def test_timeout_log_identifies_operation_without_private_exception_text(self):
        with patch.object(publisher.api,'query_inputs',side_effect=psycopg.errors.QueryCanceled('private SQL and video ID')):
            with self.assertLogs(publisher.LOGGER,level='WARNING') as logs:
                with self.assertRaises(psycopg.errors.QueryCanceled):
                    publisher.refresh('private-asset')
        report=json.loads(logs.records[0].getMessage())
        self.assertEqual(report['operation'],'input_capture')
        self.assertEqual(report['error_type'],'QueryCanceled')
        self.assertNotIn('private',logs.records[0].getMessage())
        self.assertGreaterEqual(report['operation_seconds'],0)

    def test_receipt_timeout_is_distinct_from_pipeline_query(self):
        namespace={'QueryCanceled':psycopg.errors.QueryCanceled}
        exec(compile("def read_packet():\n raise QueryCanceled('private')",'/build/video_summary_service/receipts.py','exec'),namespace)
        try:
            namespace['read_packet']()
        except psycopg.errors.QueryCanceled as error:
            self.assertEqual(publisher.failure_component(error,'input_capture'),'preparation_receipt')

    def test_late_failures_release_packets_before_next_work(self):
        class Packet:
            pass
        references = []

        def fail(asset):
            packet = Packet()
            references.append(weakref.ref(packet))
            raise RuntimeError('late publication failure')

        with patch.object(publisher, 'refresh', side_effect=fail):
            output = publisher.outcomes([str(i) for i in range(50)], workers=1)
            for result, error in output:
                self.assertEqual((result, error), ('failed', 'RuntimeError'))
                self.assertTrue(all(ref() is None for ref in references))
        self.assertEqual(len(references), 50)

    def test_every_asset_processed_once_with_mixed_outcomes(self):
        def refresh(asset):
            if asset == 'bad':
                raise ValueError('unavailable')
            return 'reused'

        with patch.object(publisher, 'refresh', side_effect=refresh) as mocked:
            results = list(publisher.outcomes(['a', 'bad', 'b'], workers=2))
        self.assertCountEqual(results, [('reused', None), ('failed', 'ValueError'), ('reused', None)])
        self.assertCountEqual([call.args[0] for call in mocked.call_args_list], ['a', 'bad', 'b'])


if __name__ == '__main__':
    unittest.main()
