"""Exercise the real Daft async executor with a global filesystem slot bound."""
import asyncio
from contextlib import redirect_stdout
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4
import daft
from run_video_backfill import main,slot

class SlotsTest(unittest.TestCase):
    def test_preflight_reconciliation_never_invokes_models(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'descriptions'/'asset';folder.mkdir(parents=True)
            (folder/'failure-1.json').write_text('{}')
            plan={'output':str(root),'profile':'test','preflight_only':True,'backfill_workers':2,
                  'backfill_manifest':{'face_candidates':[], 'description_candidates':[
                      {'asset':'asset','whole_video_saved':True,'scopes_without_gps_adapter':['video']}]}}
            path=root/'plan.json';path.write_text(json.dumps(plan))
            async def forbidden_command(*args):
                (root/'model-called').touch()
                raise AssertionError('model work forbidden')
            with patch('run_video_backfill.command',forbidden_command),redirect_stdout(io.StringIO()):
                with patch('run_video_backfill.preflight',lambda *args:{'eligible':True}):main(path)
                self.assertFalse((folder/'complete.json').exists())
                self.assertEqual(json.loads((root/'preflight-reconciliation-complete.json').read_text())['needs_review'],1)
                with patch('run_video_backfill.preflight',lambda *args:{'eligible':False}):main(path)
                self.assertFalse((root/'model-called').exists())
            self.assertEqual(json.loads((folder/'complete.json').read_text())['status'],'skipped_no_saved_location')
            self.assertEqual(json.loads((root/'preflight-reconciliation-complete.json').read_text())['needs_review'],0)
            self.assertEqual(len(list((root/'run-reports').glob('*.json'))),2)

    def test_daft_partitions_share_four_slots(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);active=root/'active';active.mkdir()
            @daft.func(return_dtype=daft.DataType.int64(),use_process=False,max_concurrency=4)
            async def witness(value: int) -> int:
                async with slot(root/'slots',4):
                    marker=active/str(uuid4());marker.touch()
                    try:
                        await asyncio.sleep(.03)
                        return len(list(active.iterdir()))
                    finally:marker.unlink()
            def run(index):
                return daft.from_pylist([{'n':i+index*10} for i in range(10)]).select(witness(daft.col('n')).alias('peak')).to_arrow().to_pylist()
            with ThreadPoolExecutor(max_workers=4) as pool:
                values=[value for batch in pool.map(run,range(4)) for value in batch]
            self.assertEqual(len(values),40)
            self.assertLessEqual(max(v['peak'] for v in values),4)
            self.assertGreater(max(v['peak'] for v in values),1)

if __name__=='__main__':unittest.main()
