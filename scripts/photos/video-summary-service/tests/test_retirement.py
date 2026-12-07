"""Failed cutover gates must never reach the host mutation."""
import importlib.util
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

PATH=Path(__file__).resolve().parents[1]/'retire_host_api.py'
SPEC=importlib.util.spec_from_file_location('retirement',PATH)
retirement=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(retirement)
IMAGE='ghcr.io/homeiac/video-summary-service@sha256:'+'a'*64


class RetirementTests(unittest.TestCase):
    def test_unmerged_pr_is_rejected(self):
        state={'state':'OPEN','baseRefName':'master','mergeCommit':None}
        with patch.object(retirement.subprocess,'check_output',return_value=json.dumps(state)), \
             patch.object(retirement.subprocess,'run') as run,patch.object(retirement,'remote') as remote:
            with self.assertRaisesRegex(ValueError,'merged_master_pr_required'):
                retirement.merged_release(1,IMAGE)
            run.assert_not_called();remote.assert_not_called()

    def test_unreviewed_script_or_digest_is_rejected(self):
        state=json.dumps({'state':'MERGED','baseRefName':'master','mergeCommit':{'oid':'a'*40}})
        for script,manifest,error in [(b'other',b'','script_differs'),(PATH.read_bytes(),'image: other','digest_mismatch')]:
            with self.subTest(error=error),patch.object(retirement.subprocess,'check_output',side_effect=[state,script,manifest]), \
                 patch.object(retirement.subprocess,'run'),patch.object(retirement,'remote') as remote:
                with self.assertRaisesRegex(ValueError,error):retirement.merged_release(1,IMAGE)
                remote.assert_not_called()

    def test_incomplete_rollout_and_wrong_image_are_rejected(self):
        for ready,image in [(0,IMAGE),(1,'other')]:
            dep={'metadata':{'generation':1},'spec':{'replicas':1,'template':{'spec':{
                'containers':[{'image':image}],'initContainers':[{'image':image}]}}},
                'status':{'observedGeneration':1,'updatedReplicas':1,'readyReplicas':ready,'availableReplicas':1}}
            with self.subTest(ready=ready,image=image),patch.object(retirement.subprocess,'check_output',return_value=json.dumps(dep)), \
                 patch.object(retirement,'remote') as remote:
                with self.assertRaises(ValueError):retirement.ready_release(IMAGE)
                remote.assert_not_called()

    def test_failed_acceptance_never_touches_host(self):
        argv=['retire','--pr','1','--expected-image',IMAGE,'--cases','private-cases','--token-file','private-token']
        with patch('sys.argv',argv),patch.object(retirement,'merged_release',return_value='a'*40), \
             patch.object(retirement,'ready_release'),patch.object(retirement.subprocess,'run',
                 return_value=subprocess.CompletedProcess([],1,'{"passed":false}','')),patch.object(retirement,'remote') as remote:
            with self.assertRaisesRegex(ValueError,'acceptance_failed'):retirement.main()
            remote.assert_not_called()


if __name__=='__main__':unittest.main()
