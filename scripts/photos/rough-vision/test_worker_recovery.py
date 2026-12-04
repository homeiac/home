"""No model calls: verify committed ACK loss and uncommitted upload recovery."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import rollout_worker as worker

class Recovery(unittest.TestCase):
    def test_committed_ack_loss_skips_upload(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'prepared.json').write_text('{}')
            manifest=worker.publication_manifest(root,'prepare');calls=[]
            def bridge(config,**p):
                calls.append(p['op']);return {'committed_readback':True,'replayed':True}
            with patch.object(worker,'bridge',bridge):worker.publish({}, {},root,manifest)
            self.assertEqual(calls,['finish']);self.assertTrue((root/'server-receipt.json').exists())
    def test_uncommitted_reuses_exact_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'prepared.json').write_text('{}')
            manifest=worker.publication_manifest(root,'prepare');calls=[]
            def bridge(config,**p):
                calls.append(p)
                if len(calls)==1:raise RuntimeError('not uploaded')
                return {'committed_readback':True}
            with patch.object(worker,'bridge',bridge):worker.publish({}, {},root,manifest)
            self.assertEqual([p['op'] for p in calls],['finish','upload','finish'])
            self.assertEqual(calls[1]['sha256'],manifest['prepared.json'])
    def test_tampered_local_bytes_reject_before_network(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'prepared.json').write_text('{}')
            manifest=worker.publication_manifest(root,'prepare');(root/'prepared.json').write_text('changed')
            with patch.object(worker,'bridge') as bridge:
                with self.assertRaisesRegex(ValueError,'retained_publication_changed'):worker.publish({}, {},root,manifest)
                bridge.assert_not_called()

if __name__=='__main__':unittest.main()
