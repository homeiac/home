"""Check refresh replay boundaries and native keyframe upload eligibility."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch,MagicMock
from general_scale_server import Service

class RefreshTests(unittest.TestCase):
    def test_remote_programs_compile(self):
        import repair_video_face_identities as repair
        import deploy_face_adapter as deploy
        import plan_video_backfill as planner
        for source in (repair.READ,repair.PROBE,repair.SYNC,deploy.INSTALL,planner.READ):
            compile(source,'remote_program','exec')
    def test_explicit_asset_and_exact_request_replay(self):
        with tempfile.TemporaryDirectory() as directory:
            service=Service.__new__(Service);service.root=Path(directory)
            service.profile='general-refresh-test';service.config={'refresh_assets':['a'],'native_store':'/existing/rollout_store.py'}
            service.db=MagicMock();service.db.execute.return_value.fetchone.return_value=(True,)
            service.admit_parent=Mock(return_value={'ok':True})
            native=SimpleNamespace(native=Mock(return_value=(None,lambda:([{'asset':'a','source_version':'v'}],{}))),source_spec=Mock(return_value={'asset':'a'}))
            with patch.dict(sys.modules,{'rollout_store':native}),patch('general_native_packet.build',return_value={'asset':'a','context':{'place':'old'}}) as build:
                with self.assertRaisesRegex(ValueError,'explicit_refresh_asset_required'):service.refresh_native('other','request')
                self.assertEqual(service.refresh_native('a','request'),{'ok':True})
                build.return_value={'asset':'a','context':{'place':'changed'}}
                self.assertEqual(service.refresh_native('a','request'),{'ok':True})
                self.assertEqual(build.call_count,1)
                self.assertEqual(service.admit_parent.call_args.args[0]['context']['place'],'old')

    def test_refresh_lock_never_admits_when_busy(self):
        service=Service.__new__(Service);service.root=Path('/unused');service.profile='general-refresh-test'
        service.config={'refresh_assets':['a'],'native_store':'/existing/rollout_store.py'}
        service.db=MagicMock();service.db.execute.return_value.fetchone.return_value=(False,)
        service.admit_parent=Mock()
        with patch.dict(sys.modules,{'rollout_store':SimpleNamespace()}):
            with self.assertRaisesRegex(ValueError,'refresh_in_progress'):service.refresh_native('a','request')
        service.admit_parent.assert_not_called()

    def test_new_upload_is_timeline_without_mutating_original(self):
        """Run the real bridge against a fake API, not real credentials or media."""
        import ast
        source=Path(__file__).resolve().parents[2]/'knowledge-index/cricket/immich_frames.py'
        bridge=next(ast.literal_eval(n.value) for n in ast.parse(source.read_text()).body
                    if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='BRIDGE' for t in n.targets))
        bridge=bridge.replace("import fs from 'node:fs/promises';","const fs={readFile:async()=> 'test-only'};")
        setup="""
const packet={asset:'original',owner:'owner',key:'fixture',image:'AA=='};
globalThis.fetch=async(url,options={})=>{
 let value;
 if(options.method==='POST'){
  if(options.body.get('visibility')!=='timeline')throw Error('ineligible upload');value={id:'frame'};
 }else if(options.method)throw Error('unexpected mutation');
 else if(url.endsWith('/assets/original'))value={ownerId:'owner',fileCreatedAt:'2000-01-01'};
 else if(url.endsWith('/users/me'))value={id:'owner'};
 else if(url.endsWith('/assets/frame'))value={ownerId:'owner',visibility:'timeline'};
 else if(url.includes('/faces?'))value=[];
 else throw Error('unexpected endpoint');
 return {ok:true,status:200,json:async()=>value};
};
"""
        result=subprocess.run(['node','--input-type=module','-'],input=setup+bridge,text=True,capture_output=True,check=True)
        self.assertEqual(json.loads(result.stdout)['visibility'],'timeline')

if __name__=='__main__':unittest.main()
