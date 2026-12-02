"""Cache continuation preserves old immutable runtime; model requests stay new."""
import copy
import unittest
from controller import retained_cache_arguments

class CacheGeometryTests(unittest.TestCase):
    def test_geometry_only_change_keeps_registered_copy(self):
        old={'operation':'cache','runtime':{'backend':'pve','target':'vm107','python':'/python','module_root':'/old','qualification_sha256':'old-receipt',
            'execution_profile':{'code_sha256':{'cricket.display_geometry':'old','other':'same'},'models':['same']}}}
        new=copy.deepcopy(old);new['runtime']['module_root']='/new';new['runtime']['execution_profile']['code_sha256']['cricket.display_geometry']='new'
        new['runtime']['qualification_sha256']='new-receipt'
        self.assertEqual(retained_cache_arguments(old,new),old)
        self.assertEqual(new['runtime']['module_root'],'/new')
        for field,value in [('target','other'),('python','other'),('backend','other')]:
            bad=copy.deepcopy(new);bad['runtime'][field]=value
            with self.assertRaises(ValueError):retained_cache_arguments(old,bad)
        bad=copy.deepcopy(new);bad['runtime']['execution_profile']['models']=['different']
        with self.assertRaises(ValueError):retained_cache_arguments(old,bad)
        chunk={**new,'operation':'chunk'}
        self.assertIs(retained_cache_arguments(old,chunk),chunk)

if __name__=='__main__':unittest.main()
