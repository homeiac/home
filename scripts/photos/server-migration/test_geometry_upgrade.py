"""A decoder correction cannot retire arbitrary failed or successful work."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from geometry_upgrade import validate_failure,validate_delta,selected_parent,warm_metadata,BACKEND
from unittest.mock import Mock

class UpgradeTests(unittest.TestCase):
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
