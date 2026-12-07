"""Coverage must distinguish unavailable, pending and unusable current output."""
import copy
from contextlib import redirect_stdout
import io
import json
import unittest
import weakref
from unittest.mock import patch

from video_summary_service.coverage import classify, run, ForbiddenCall
from publication_operator import publisher_pod
from video_summary_service import api, reader
import check_current_publications


class CoverageTests(unittest.TestCase):
    def test_forbidden_call_counter_does_not_retain_evidence(self):
        class Packet:
            pass
        packet = Packet()
        reference = weakref.ref(packet)
        guard = ForbiddenCall('forbidden')
        try:
            guard(packet)
        except AssertionError:
            pass
        del packet
        self.assertIsNone(reference())
        self.assertEqual(guard.call_count, 1)

    def test_empty_or_ambiguous_input_is_never_current(self):
        self.assertEqual(classify([]), 'input_unavailable')
        self.assertEqual(classify([{}, {}]), 'input_unavailable')

    def test_current_requires_saved_narrative(self):
        row = {'summary_publication': {'status': 'current'}}
        self.assertEqual(classify([row]), 'invalid_current')
        row['summary'] = 'Saved narrative'
        self.assertEqual(classify([row]), 'current')

    def test_pending_unavailable_and_invalid_are_separate(self):
        for status in ('pending', 'input_unavailable'):
            self.assertEqual(classify([{'summary_publication': {'status': status}}]), status)
        self.assertEqual(classify([{}]), 'invalid_status')

    def run_probe(self, catalogs, query):
        output = io.StringIO()
        with patch.object(api, 'query_catalog', side_effect=catalogs), \
             patch.object(api, 'query_video', side_effect=query), redirect_stdout(output):
            exit_code = run()
        return exit_code, json.loads(output.getvalue().splitlines()[-1])

    def test_reader_imported_identity_binding_cannot_evade_guard(self):
        code, report = self.run_probe([[{'asset': 'a'}]] * 2,
                                     lambda asset: reader.resolve_scope())
        self.assertEqual(code, 1)
        self.assertEqual(report['counts']['failed'], 1)
        self.assertEqual(report['forbidden_calls']['identity_binding'], 1)

    def test_catalog_growth_prevents_complete_claim(self):
        code, report = self.run_probe([[{'asset': 'a'}], [{'asset': 'a'}, {'asset': 'b'}]],
            lambda asset: [{'summary': 'Saved', 'summary_publication': {'status': 'current'}}])
        self.assertEqual(code, 1)
        self.assertEqual(report['added'], 1)
        self.assertEqual(report['counts']['current'], 1)

    def test_unavailable_authority_is_reported_separately(self):
        code, report = self.run_probe([[{'asset': 'a'}]] * 2, lambda asset: [{
            'summary_publication': {'status': 'input_unavailable'},
            'saved_preparation': {'status': 'verified'},
            'immich_saved_context': {'status': 'unavailable'},
            'gps_enrichment': {'status': 'available'}}])
        self.assertEqual(code, 1)
        self.assertEqual(report['unavailable_inputs'][0]['immich'], 'unavailable')

    def test_stable_current_catalog_passes(self):
        code, report = self.run_probe([[{'asset': 'a'}]] * 2,
            lambda asset: [{'summary': 'Saved', 'summary_publication': {'status': 'current'}}])
        self.assertEqual(code, 0)
        self.assertTrue(report['passed'])

    def test_empty_catalog_never_passes(self):
        code, report = self.run_probe([[], []], lambda asset: [])
        self.assertEqual(code, 1)
        self.assertFalse(report['passed'])

    def test_operator_reads_job_logs_and_never_executes_inside_publisher(self):
        job = {'status': {'succeeded': 1}}
        pods = {'items': [{'metadata': {'name': 'coverage-test'},
                          'spec': {'containers': [{'image': 'pinned'}]},
                          'status': {'phase': 'Succeeded'}}]}
        with patch('sys.argv', ['check_current_publications.py', '--job', 'video-summary-coverage-test']), \
             patch.object(check_current_publications.subprocess, 'check_output',
                          side_effect=[json.dumps(job), json.dumps(pods)]) as reads, \
             patch.object(check_current_publications.subprocess, 'run') as logs, \
             redirect_stdout(io.StringIO()):
            check_current_publications.main()
        commands = [call.args[0] for call in reads.call_args_list + logs.call_args_list]
        self.assertTrue(all('exec' not in cmd and 'create' not in cmd for cmd in commands))
        self.assertIn('logs', commands[-1])


class PublisherPodTests(unittest.TestCase):
    def setUp(self):
        self.image = 'ghcr.io/homeiac/video-summary-service@sha256:' + '1' * 64
        self.cron = {'spec': {'jobTemplate': {'spec': {'template': {'spec': {'containers': [
            {'name': 'publisher', 'image': self.image}]}}}}}}
        self.pod = {'metadata': {'name': 'candidate'}, 'spec': {'containers': [
            {'name': 'publisher', 'image': self.image}]}, 'status': {'phase': 'Running',
            'containerStatuses': [{'name': 'publisher', 'ready': True,
                'state': {'running': {}}, 'imageID': self.image}]}}

    def test_selects_named_container_at_verified_digest(self):
        self.pod['spec']['containers'].insert(0, {'name': 'sidecar', 'image': 'unrelated'})
        self.assertEqual(publisher_pod(self.cron, [self.pod]), ('candidate', self.image))

    def test_matching_sidecar_cannot_hide_wrong_publisher(self):
        self.pod['spec']['containers'][0]['image'] = 'wrong'
        self.pod['spec']['containers'].insert(0, {'name': 'sidecar', 'image': self.image})
        with self.assertRaises(ValueError):
            publisher_pod(self.cron, [self.pod])

    def test_terminating_unready_or_wrong_runtime_image_is_rejected(self):
        for mutate in (lambda p: p['metadata'].update(deletionTimestamp='now'),
                       lambda p: p['status']['containerStatuses'][0].update(ready=False),
                       lambda p: p['status']['containerStatuses'][0].update(imageID='wrong')):
            pod = copy.deepcopy(self.pod)
            mutate(pod)
            with self.assertRaises(ValueError):
                publisher_pod(self.cron, [pod])

    def test_ambiguous_pods_and_mutable_image_are_rejected(self):
        with self.assertRaises(ValueError):
            publisher_pod(self.cron, [self.pod, self.pod])
        self.cron['spec']['jobTemplate']['spec']['template']['spec']['containers'][0]['image'] = 'latest'
        with self.assertRaises(ValueError):
            publisher_pod(self.cron, [self.pod])


if __name__ == '__main__':
    unittest.main()
