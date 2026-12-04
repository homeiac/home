"""Ensure collector retention cannot create duplicate or ghost worker series."""
import unittest
from metrics import payload


class Metrics(unittest.TestCase):
    def value(self, observed=1, stage='action'):
        return {'observed': observed, 'states': {'running': 1}, 'counts': {}, 'workers': {},
                'stage_seconds': {}, 'oldest_pending_seconds': 0,
                'active': {'worker': 'gpu', 'backend': 'cuda', 'stage': stage, 'asset': 'a', 'observed': observed}}

    def points(self, value):
        return [(m['name'], p) for m in value['resourceMetrics'][0]['scopeMetrics'][0]['metrics'] for p in m['gauge']['dataPoints']]

    def test_clock_change_never_duplicates_series(self):
        points = self.points(payload(self.value(2), self.value(1)))
        keys = [(name, tuple((a['key'], a['value']['stringValue']) for a in p['attributes'])) for name, p in points]
        self.assertEqual(len(keys), len(set(keys)))

    def test_idle_resets_previous_active_series(self):
        points = self.points(payload(self.value(2, 'idle'), self.value(1)))
        active = [p for name, p in points if name.endswith('worker_active')]
        self.assertEqual([p['asDouble'] for p in active], [0, 0])


if __name__ == '__main__':
    unittest.main()
