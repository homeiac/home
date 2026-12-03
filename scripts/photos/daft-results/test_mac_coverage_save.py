"""Replay must not reopen or truncate an already committed external proof."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from record_mac_coverage import SAVE


class MacSaveTest(unittest.TestCase):
    def test_replay_does_not_write_committed_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            report={'videos':[],'proof':'original'}
            raw=json.dumps(report,sort_keys=True).encode()
            pin=hashlib.sha256(raw).hexdigest()
            path=root/(pin+'.json');path.write_bytes(raw)
            prefix='''import pathlib
original=pathlib.Path.open
def guarded(self,mode='r',*args,**kwargs):
 if self.exists() and ('w' in mode or 'a' in mode):raise RuntimeError('immutable_proof_reopened_for_write')
 return original(self,mode,*args,**kwargs)
pathlib.Path.open=guarded
'''
            code=prefix+SAVE.replace('/var/lib/household-video/coordinator-v1/evidence-coverage/external',directory)
            result=subprocess.run(['python3','-c',code],input=json.dumps({'report':report,'sha256':pin}),capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(path.read_bytes(),raw)


if __name__=='__main__':
    unittest.main()
