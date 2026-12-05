"""Normal database queries preserve review masks without touching host files."""
import contextlib
import io
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch
from query_general import READ


class ReadPath(unittest.TestCase):
    def test_db_only_with_raw_and_masked_scores(self):
        value={'scopes':[{'id':'video','actors':[{'track':'T1','roles':[],
                 'appearance':{'value':'light trousers','usable_confidence':.9}}]}]}
        meta={'host_root':'/unavailable/audit/files','projection_sha256':'digest',
              'review_annotations':[{'scope':'video','track':'T1','field':'appearance',
                                    'value':'light trousers','disposition':'contradicted','reason':'skirt'}]}
        class DB:
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def execute(self,*args):return SimpleNamespace(fetchone=lambda:(value,'digest',meta,True))
        module=ModuleType('rollout_store');module.native=lambda:(DB,None)
        out=io.StringIO()
        with patch.dict(sys.modules,{'rollout_store':module}), patch.object(sys,'stdin',io.StringIO(json.dumps({'run':'run','server_script':'/existing/store.py'}))), patch.object(Path,'read_bytes',side_effect=AssertionError('file_read')),contextlib.redirect_stdout(out):
            exec(READ,{})
        result=json.loads(out.getvalue())
        self.assertEqual(result['result']['scopes'][0]['actors'][0]['appearance']['usable_confidence'],.9)
        self.assertIsNone(result['usable_result']['scopes'][0]['actors'][0]['appearance']['usable_confidence'])


if __name__=='__main__':unittest.main()
