"""Qualify the actual Daft worker's coverage-only saved-reply recovery."""
from contextlib import nullcontext
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    import daft
except ImportError:
    daft = None


@unittest.skipIf(daft is None, 'Daft is unavailable')
class DaftSummaryTests(unittest.TestCase):
    def test_coverage_ack_loss_reuses_claim_without_starting_provider(self):
        import general_scale_worker as worker

        calls = []
        receipt = {'run': 'general-draft-task', 'new_model_calls': 0}
        claim = {'id': 'draft-task', 'asset': 'sample-video', 'current_attempt': True, 'status': 'running',
                 'payload': {'summary_revision': {'mode': 'carry'}}}

        class Client:
            def call(self, action, **kwargs):
                calls.append((action, kwargs.get('claim_id')))
                if action == 'claim':
                    return {'result': claim.copy()}
                if action == 'finish_coverage':
                    claim.update(status='complete', attempt_receipt={'publication': receipt})
                    raise OSError('simulated lost acknowledgement')
                if action == 'report_error':
                    return {'result': None}
                raise AssertionError(f'unexpected request: {action}')

        class Clock:
            def span(self, *args, **kwargs):
                return nullcontext()

            def carrier(self):
                return {}

            def flush(self):
                return {}

        with TemporaryDirectory() as folder:
            path = Path(folder)/'plan.json'
            path.write_text(json.dumps({'output':str(path.parent/'attempt'), 'kind':'general_video',
                'owner':'test', 'profile':'general-test', 'physical_host':'test-host',
                'claim_id':'same-claim', 'config':{}, 'release':{}}))
            with patch.object(worker, 'session', return_value=Client()), patch.object(
                    worker, 'GeneralScaleTelemetry', return_value=Clock()):
                @daft.func(return_dtype=daft.DataType.string(), max_retries=2, use_process=False)
                def attempt(path: str) -> str:
                    return worker.execute(path)

                frame = daft.from_pylist([{'plan':str(path)}])
                result, = frame.select(attempt(frame['plan']).alias('result')).to_arrow().to_pylist()
        self.assertEqual(json.loads(result['result'])['status'], 'recovered_completion')
        self.assertEqual(calls, [('claim', 'same-claim'), ('finish_coverage', None),
                                 ('report_error', None), ('claim', 'same-claim')])
