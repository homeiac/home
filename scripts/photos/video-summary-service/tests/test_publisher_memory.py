"""Completed failures must not retain a catalog's worth of evidence packets."""
import unittest
from unittest.mock import patch
import weakref

from video_summary_service import publisher


class PublisherMemoryTests(unittest.TestCase):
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
