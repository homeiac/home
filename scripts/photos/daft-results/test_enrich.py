"""Counterexamples for read-only reuse and actual Daft image execution."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import daft
from daft.functions import decode_image
from PIL import Image

from enrich import make_rows, image_metrics


class ReuseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        image = io.BytesIO()
        Image.new('RGB', (16, 12), (100, 120, 140)).save(image, format='JPEG')
        self.image = image.getvalue()
        (self.root/'retained.jpg').write_bytes(self.image)
        payload = {'source_sha256': 'source', 'profile': {'version': 1}, 'observations': [
            {'sample_id': 's1', 'pose_state': 'unsupported', 'landmarks': None}], 'samples': [
            {'id': 's1', 'file': 'retained.jpg', 'sha256': hashlib.sha256(self.image).hexdigest(),
             'time': 0.0, 'pts': 0, 'time_base': '1/30', 'geometry': {'output': [16, 12]}}]}
        raw = json.dumps({'payload': payload}).encode()
        (self.root/'manifest.json').write_bytes(raw)
        self.audit = {'examples': [{'asset': 'a', 'reference': str(self.root/'manifest.json'),
                                    'digest': hashlib.sha256(raw).hexdigest()}]}

    def test_reuse_preserves_unsupported_pose(self) -> None:
        before = (self.root/'manifest.json').read_bytes()
        rows, counts = make_rows(self.audit, 1)
        self.assertEqual(counts, {'selected': 1})
        self.assertEqual(rows[0]['existing_pose_count'], 0)
        self.assertEqual(rows[0]['existing_body_count'], 1)
        self.assertEqual(rows[0]['image_bytes'], self.image)
        self.assertEqual(before, (self.root/'manifest.json').read_bytes())

    def test_rejects_same_path_frame_replacement(self) -> None:
        (self.root/'retained.jpg').write_bytes(b'replacement')
        with self.assertRaisesRegex(ValueError, 'retained_frame_digest_mismatch'):
            make_rows(self.audit, 1)

    def test_rejects_manifest_replacement(self) -> None:
        (self.root/'manifest.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'manifest_changed'):
            make_rows(self.audit, 1)

    def test_missing_frame_does_not_trigger_model_or_recreate(self) -> None:
        (self.root/'retained.jpg').unlink()
        with self.assertRaisesRegex(ValueError, 'no_verified_frames'):
            make_rows(self.audit, 1)
        self.assertFalse((self.root/'retained.jpg').exists())

    def test_actual_daft_image_decode_and_enrichment(self) -> None:
        rows, _ = make_rows(self.audit, 1)
        frame = daft.from_pylist(rows).with_column('image', decode_image(daft.col('image_bytes')))
        result = frame.select(image_metrics(daft.col('image')).alias('metrics')).to_pydict()
        metrics = json.loads(result['metrics'][0])
        self.assertEqual((metrics['width'], metrics['height']), (16, 12))
        self.assertEqual(metrics['dhash64'], '0000000000000000')


if __name__ == '__main__':
    unittest.main()
