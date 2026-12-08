"""Exercise actual Daft retries and retained claim plans without model calls."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from enrichment_repository import encoded
import run_backfill_fleet as fleet


class Finished(Exception):pass


class FleetTests(unittest.TestCase):
    def test_compute_retry_keeps_claim_and_restart_reuses_active_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);path=root/'worker.json'
            plan={'output':str(root),'profile':'general-test','physical_host':'Mac','owner':'test',
                  'config':{},'release':{},'backfill_fleet':True}
            path.write_bytes(encoded(plan));(root/'active.json').write_bytes(encoded({'id':'retained-attempt'}))
            calls=[]
            def execute(path):
                child=json.loads(Path(path).read_bytes());calls.append((child['kind'],child['claim_id']))
                if len(calls)==1:raise RuntimeError('lost_compute_response')
                return json.dumps({'status':'no_eligible_work'})
            with patch.object(fleet,'execute',execute),patch.object(fleet.time,'sleep',side_effect=Finished),patch.object(fleet,'close_sessions'):
                with self.assertRaises(Finished):fleet.main(path)
            self.assertEqual(calls[0],calls[1])
            self.assertTrue(all(claim.startswith('retained-attempt-') for _,claim in calls))
            self.assertFalse((root/'active.json').exists())
            self.assertTrue((root/'attempts/retained-attempt/iteration-complete.json').exists())


if __name__=='__main__':unittest.main()
