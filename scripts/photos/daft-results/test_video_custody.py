"""Retained frame reuse must detect corruption and path escape."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from video_inputs import verify_saved


class Custody(unittest.TestCase):
    def test_changed_or_missing_frame_cannot_be_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path=root/'0.jpg';path.write_bytes(b'retained')
            receipt={'hardware_decode':True,'frames':[{'file':'0.jpg','sha256':hashlib.sha256(b'retained').hexdigest()}]}
            self.assertEqual(verify_saved(root,receipt),receipt)
            path.write_bytes(b'corrupt')
            with self.assertRaisesRegex(ValueError,'frame_custody'):verify_saved(root,receipt)
            path.unlink()
            with self.assertRaises(FileNotFoundError):verify_saved(root,receipt)

    def test_reference_cannot_escape_retained_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            receipt={'hardware_decode':True,'frames':[{'file':'../other.jpg','sha256':'untrusted'}]}
            with self.assertRaisesRegex(ValueError,'frame_path_scope'):verify_saved(Path(directory),receipt)

    def test_no_software_or_empty_receipt(self):
        for value in ({'hardware_decode':False,'frames':[{}]}, {'hardware_decode':True,'frames':[]}):
            with self.assertRaisesRegex(ValueError,'invalid_saved_decode'):verify_saved(Path('/tmp'),value)


if __name__=='__main__':unittest.main()
