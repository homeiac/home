"""Retained frame reuse must detect corruption and path escape."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from video_inputs import find_saved, verify_saved


class Custody(unittest.TestCase):
    def test_management_change_reuses_only_identical_decoder_and_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);old=root/'old-management-profile';old.mkdir()
            (old/'0.jpg').write_bytes(b'retained')
            pins={'gpu_video.py':'decoder','display_geometry.py':'geometry'}
            value={'source_version':'exact-version','hardware_decode':True,'av':'17.0.1',
                'code_sha256':{**pins,'video_job.py':'old-manager'},'executor':'gpu-pod',
                'frames':[{'file':'0.jpg','sha256':hashlib.sha256(b'retained').hexdigest()}]}
            receipt=old/'provisional.json';receipt.write_text(json.dumps(value))
            live={'gpu-pod':{'image':'pinned-image','uid':'pod-uid'}}
            self.assertEqual(find_saved(root,'exact-version',pins,'pinned-image',live)[0],receipt)
            self.assertIsNone(find_saved(root,'changed-version',pins,'pinned-image',live))
            self.assertIsNone(find_saved(root,'exact-version',{**pins,'gpu_video.py':'changed'},'pinned-image',live))
            self.assertIsNone(find_saved(root,'exact-version',pins,'other-image',live))
            self.assertIsNone(find_saved(root,'exact-version',pins,'pinned-image',{}))
            value['producer_image']='pinned-image';receipt.write_text(json.dumps(value))
            self.assertIsNotNone(find_saved(root,'exact-version',pins,'pinned-image',{}))
            (old/'0.jpg').write_bytes(b'corrupt')
            self.assertIsNone(find_saved(root,'exact-version',pins,'pinned-image',{}))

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
