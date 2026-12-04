"""Native row identity alone must not allow the row to move to another image."""
import unittest
from general_validation import validate_observation_sample

class ObservationBindingTest(unittest.TestCase):
    def test_actual_sample_and_clock_required(self):
        row={'sample_id':'sample-a','time':1.25}
        validate_observation_sample(row,{'id':'sample-a','time':1.25})
        for sample in ({'id':'sample-b','time':1.25},{'id':'sample-a','time':2.5}):
            with self.assertRaisesRegex(ValueError,'observation_panel_sample_time'):
                validate_observation_sample(row,sample)

if __name__=='__main__':unittest.main()
