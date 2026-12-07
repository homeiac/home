"""Check that backpressure applies only to new uploads and fails open on stale data."""

import asyncio
import time
import unittest

from face_recognition_admission import RecognitionAdmission


class AdmissionTests(unittest.IsolatedAsyncioTestCase):
    async def test_upload_waits_until_recognition_can_run(self):
        admission = RecognitionAdmission(lambda _: [])
        admission.blocking = True
        admission.observed = time.monotonic()
        upload = asyncio.create_task(admission.wait_for_upload())
        await asyncio.sleep(0)
        self.assertFalse(upload.done())
        self.assertEqual(admission.deferred, 1)
        admission.blocking = False
        admission.changed.set()
        await asyncio.wait_for(upload, 1)

    async def test_stale_probe_does_not_hold_uploads(self):
        admission = RecognitionAdmission(lambda _: [])
        admission.blocking = True
        admission.observed = time.monotonic() - 10
        await asyncio.wait_for(admission.wait_for_upload(), 1)
        self.assertEqual(admission.deferred, 0)

    def test_read_boundaries(self):
        self.assertFalse(RecognitionAdmission.creates_frames([{'frame_asset': 'existing'}]))
        self.assertTrue(RecognitionAdmission.creates_frames([{'frame_asset': None}]))
