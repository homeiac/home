"""A decoder correction cannot retire arbitrary failed or successful work."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from geometry_upgrade import validate_failure,validate_delta,selected_parent,warm_metadata,recovery_candidates,rebase_backend,validate_replacement,BACKEND
from unittest.mock import Mock

class UpgradeTests(unittest.TestCase):
    def test_disabled_recovery_requires_selected_qualified_healthy_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            release=Path(folder);runtime=release/'runtime.json'
            runtime.write_text(json.dumps({'execution_profile':{'code_sha256':{'cricket.display_geometry':'qualified'}}}))
            import hashlib
            config={'disabled_backends':['disabled'],'backends':{'disabled':{},'healthy':{
                'runtime':{'path':str(runtime),'sha256':hashlib.sha256(runtime.read_bytes()).hexdigest()}}}}
            q={'backend':'healthy','tests_passed':6,'geometry_sha256':'qualified'}
            before=copy.deepcopy(config);validate_replacement(config,q,release,'disabled');self.assertEqual(config,before)
            for mutation in ('enabled_target','disabled_replacement','wrong_pin','wrong_tests','wrong_geometry'):
                cfg=copy.deepcopy(config);receipt=copy.deepcopy(q)
                if mutation=='enabled_target':cfg['disabled_backends']=[]
                if mutation=='disabled_replacement':cfg['disabled_backends'].append('healthy')
                if mutation=='wrong_pin':cfg['backends']['healthy']['runtime']['sha256']='changed'
                if mutation=='wrong_tests':receipt['tests_passed']=5
                if mutation=='wrong_geometry':receipt['geometry_sha256']='changed'
                with self.subTest(mutation=mutation),self.assertRaises(ValueError):validate_replacement(cfg,receipt,release,'disabled')
    def test_archived_failure_requires_distinct_boot_exact_request_and_fresh_cleanup(self):
        expected='c'*64;old_boot='a'*32;new_boot='b'*32
        unit={'LoadState':'not-found','ActiveState':'inactive','MainPID':'0','ControlGroup':''}
        guard={'request_sha256':expected,'child_waited':True,'exit':1,'reason':None}
        def record(message,invocation=None):return {'boot':old_boot,'invocation':invocation,'message':message}
        archive={'current_boot_id':new_boot,'request_sha256':expected,'guard':guard,'records':[
            record('Started exact-unit'),record('File cricket/display_geometry.py','invocation'),
            record('ValueError: unknown_sample_aspect_ratio','invocation'),
            record('unit: Main process exited, code=exited, status=1/FAILURE'),
            record("unit: Failed with result 'exit-code'.")]}
        proof={'compute_reaped':True,'cleanup':{'unit':unit,'native_proof':{'return_absent':True,'guard':guard}}}
        log='cricket/display_geometry.py\nValueError: unknown_sample_aspect_ratio'
        validate_failure(unit,log,proof,archive,expected)
        for mutation in ('same_boot','wrong_request','changed_guard','wrong_invocation','missing_exit','later_start'):
            bad=copy.deepcopy(archive)
            if mutation=='same_boot':bad['current_boot_id']=old_boot
            if mutation=='wrong_request':bad['request_sha256']='d'*64
            if mutation=='changed_guard':bad['guard']['exit']=0
            if mutation=='wrong_invocation':bad['records'][1]['invocation']='another'
            if mutation=='missing_exit':bad['records'].pop()
            if mutation=='later_start':bad['records'].append(record('Started another invocation'))
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):validate_failure(unit,log,proof,bad,expected)
        with self.assertRaises(ValueError):validate_failure(unit,log,{**proof,'compute_reaped':False},archive,expected)
        with self.assertRaises(ValueError):validate_failure({**unit,'MainPID':'123'},log,proof,archive,expected)
        with self.assertRaises(ValueError):validate_failure(unit,log,proof)
    def test_retry_preserves_later_other_backend_selections(self):
        old={'backends':{BACKEND:{'profile':'old'},'other':{'profile':'old'}},'owner':'same'}
        new=copy.deepcopy(old);new['backends'][BACKEND]={'profile':'qualified'}
        current=copy.deepcopy(new);current['backends']['other']={'profile':'later'}
        before,after=rebase_backend(current,old,new,BACKEND)
        self.assertEqual(after,current)
        self.assertEqual(before['backends']['other'],current['backends']['other'])
        current['owner']='changed'
        with self.assertRaisesRegex(ValueError,'policy_or_owner_changed'):rebase_backend(current,old,new,BACKEND)
        current['owner']='same';current['backends'][BACKEND]={'profile':'unrelated'}
        with self.assertRaisesRegex(ValueError,'backend_selection_changed'):rebase_backend(current,old,new,BACKEND)
    def test_selected_backend_can_recover_another_asset_without_touching_new_work(self):
        old={'decoder':'old'};new={'decoder':'qualified'}
        def child(state='issued',profile=old,**extra):
            return {'backend':BACKEND,'state':state,'request':{'execution_profile':profile},**extra}
        first={'enrollment':{'parent_claim':{'asset':'first'}},'children':[child('released')]}
        remaining=child();second={'enrollment':{'parent_claim':{'asset':'second'}},
            'children':[remaining,child(profile=new),child(accepted={'new_chunk':True}),child('retained_native')]}
        state={'parents':[first,second]}
        self.assertEqual(recovery_candidates(state,BACKEND,'second',old),[(second,remaining)])
        self.assertEqual(recovery_candidates(state,BACKEND,None,old),[(second,remaining)])
        self.assertEqual(recovery_candidates(state,BACKEND,'first',old),[])
        remaining['state']='released'
        self.assertEqual(recovery_candidates(state,BACKEND,None,old),[])
    def test_metadata_wait_retries_only_reaped_transient_failure(self):
        class NativeUnavailable(Exception):pass
        owner=Mock();pause=Mock();parent={'enrollment':{'parent_claim':{'asset':'target'}}}
        owner.observation_authority.side_effect=[NativeUnavailable('fresh_metadata_unavailable:reaped'),{'authorized':True}]
        self.assertEqual(warm_metadata(owner,parent,{'exact':'request'},3,pause),{'authorized':True})
        pause.assert_called_once_with(3)
        for error in (ValueError('observation_source_changed'),NativeUnavailable('fresh_metadata_unavailable:cleanup_unconfirmed')):
            owner.observation_authority.side_effect=error
            with self.assertRaises(type(error)):warm_metadata(owner,parent,{},3,pause)
    def test_first_video_selection_preserves_other_claims(self):
        parent={'enrollment':{'parent_claim':{'asset':'target'}}}
        self.assertTrue(selected_parent(parent,'target'))
        self.assertFalse(selected_parent(parent,'different'))
        self.assertTrue(selected_parent(parent,None))
        self.assertFalse(selected_parent({'state':'no_claim','children':[]},'target'))
    def test_exact_failed_geometry_requires_absence_and_reap(self):
        unit={'ActiveState':'failed','Result':'exit-code','ExecMainStatus':'1'}
        log='cricket/display_geometry.py\nValueError: unknown_or_non_square_pixels'
        proof={'compute_reaped':True,'cleanup':{'native_proof':{'return_absent':True}}}
        validate_failure(unit,log,proof)
        validate_failure(unit,log.replace('unknown_or_non_square_pixels','unknown_sample_aspect_ratio'),proof)
        with self.assertRaises(ValueError):validate_failure(unit,log.replace('unknown_or_non_square_pixels','unknown_sample_aspect_ratio_other'),proof)
        for field,value in [('ActiveState','active'),('Result','success'),('ExecMainStatus','0')]:
            with self.assertRaises(ValueError):validate_failure({**unit,field:value},log,proof)
        with self.assertRaises(ValueError):validate_failure(unit,'unrelated failure',proof)
        with self.assertRaises(ValueError):validate_failure(unit,log,{**proof,'compute_reaped':False})
        with self.assertRaises(ValueError):validate_failure(unit,log,{'compute_reaped':True,'cleanup':{'native_proof':{'return_absent':False}}})

    def test_only_geometry_profile_and_pins_may_change(self):
        with tempfile.TemporaryDirectory() as folder:
            old=Path(folder)/'old.json';new=Path(folder)/'new.json'
            a={'code_sha256':{'cricket.display_geometry':'old','motion':'same'},'models':['same']}
            b=copy.deepcopy(a);b['code_sha256']['cricket.display_geometry']='new'
            old.write_text(json.dumps({'execution_profile':a}));new.write_text(json.dumps({'execution_profile':b}))
            cfg={'backends':{BACKEND:{'runtime':{'path':str(old)},'runtime_pins':{},'offered_increment':2}},'policy':{'unchanged':True}}
            candidate=copy.deepcopy(cfg);candidate['backends'][BACKEND]['runtime']['path']=str(new)
            validate_delta(cfg,candidate,'new')
            candidate['policy']['unchanged']=False
            with self.assertRaisesRegex(ValueError,'unrelated'):validate_delta(cfg,candidate,'new')
            candidate['policy']['unchanged']=True;b['models']=['different'];new.write_text(json.dumps({'execution_profile':b}))
            with self.assertRaisesRegex(ValueError,'profile'):validate_delta(cfg,candidate,'new')

if __name__=='__main__':unittest.main()
