"""Real phone metadata regressions and compatible geometry coordinate checks."""
import importlib.util
from pathlib import Path
import unittest
import numpy as np

PATH = Path(__file__).resolve().parents[1] / 'server-migration/display_geometry.py'
spec = importlib.util.spec_from_file_location('phone_geometry', PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class PhoneGeometryTests(unittest.TestCase):
    def test_cropped_rotated_phone_corners(self):
        stream = {'codec_name': 'hevc', 'width': 1440, 'height': 1080, 'pix_fmt': 'yuv420p',
                  'side_data_list': [
                      {'side_data_type': 'Frame Cropping', 'crop_top': 50,
                       'crop_bottom': 50, 'crop_left': 66, 'crop_right': 66},
                      {'side_data_type': 'Display Matrix', 'rotation': -90,
                       'displaymatrix': '0: 0 65536 0\n1: -65536 0 0\n2: 70778880 0 1073741824'}]}
        transform, w, h, proof = module.geometry(stream, 960)
        self.assertEqual(transform, 'transpose=clock,')
        self.assertEqual((w, h), (720, 960))
        self.assertEqual(proof['cropped_extent'], [1308, 980])
        self.assertEqual(proof['rebased_display_translation'], [1080, 0])
        points = np.array([[66, 50, 1], [1374, 50, 1], [66, 1030, 1], [1374, 1030, 1]]).T
        forward = np.array(proof['source_to_output'])
        mapped = (forward @ points)[:2]
        np.testing.assert_allclose(mapped.min(axis=1), [0, 0], atol=1e-10)
        np.testing.assert_allclose(mapped.max(axis=1), [w, h])
        np.testing.assert_allclose(np.array(proof['output_to_source']) @ forward, np.eye(3), atol=1e-10)

    def test_unspecified_is_explicit_and_invalid_is_rejected(self):
        for sar in (None, 'N/A', '0:1'):
            _, _, _, proof = module.geometry({'width': 1440, 'height': 1080, 'sample_aspect_ratio': sar}, 960)
            self.assertEqual(proof['source_sample_aspect_ratio'], sar)
            self.assertEqual(proof['aspect_ratio_basis'], 'encoded_pixel_grid_unspecified_sar')
        for sar in ('', '-1:2', '1:0', 'bad'):
            with self.assertRaises(ValueError):
                module.geometry({'width': 1440, 'height': 1080, 'sample_aspect_ratio': sar}, 960)

    def test_reflection_and_invalid_crop_rejected(self):
        for side in (
            {'side_data_type': 'Display Matrix', 'rotation': 0, 'displaymatrix': '0: -65536 0 0\n1: 0 65536 0\n2: 0 0 1073741824'},
            {'side_data_type': 'Frame Cropping', 'crop_left': 1440},
            {'side_data_type': 'Frame Cropping', 'crop_left': -1},
        ):
            with self.assertRaises(ValueError):
                module.geometry({'width': 1440, 'height': 1080, 'side_data_list': [side]}, 960)

    def test_odd_phone_crop_matches_native_chroma_rounding(self):
        stream = {'width': 960, 'height': 720, 'pix_fmt': 'yuv420p', 'side_data_list': [
            {'side_data_type': 'Frame Cropping', 'crop_top': 33, 'crop_bottom': 34,
             'crop_left': 44, 'crop_right': 44}]}
        _, _, _, proof = module.geometry(stream, 960)
        self.assertEqual(proof['cropped_extent'], [872, 652])
        self.assertEqual(proof['source_crop'], {'left': 44, 'right': 44, 'top': 32, 'bottom': 36})


if __name__ == '__main__':
    unittest.main()
