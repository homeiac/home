"""Interrupted custody installation must not publish a partial final file."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from recover_legacy import seal


class Custody(unittest.TestCase):
    def test_failure_before_link_leaves_no_final_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'frame.jpg'
            with patch('recover_legacy.os.link',side_effect=OSError('interrupted')):
                with self.assertRaises(OSError):seal(path,b'complete frame bytes')
            self.assertFalse(path.exists())
            seal(path,b'complete frame bytes')
            self.assertEqual(path.read_bytes(),b'complete frame bytes')

    def test_conflicting_custody_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'frame.jpg';path.write_bytes(b'original')
            with self.assertRaisesRegex(ValueError,'existing_custody_conflict'):seal(path,b'changed')
            self.assertEqual(path.read_bytes(),b'original')
            seal(path,b'original')

    def test_symlink_not_promoted_as_custody(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);target=root/'target';target.write_bytes(b'bytes')
            path=root/'link';path.symlink_to(target)
            with self.assertRaisesRegex(ValueError,'existing_custody_conflict'):seal(path,b'bytes')


if __name__=='__main__':unittest.main()
