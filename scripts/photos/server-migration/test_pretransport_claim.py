"""A stale, different-generation or unclosed archive cannot authorize release."""
import copy
import unittest
from recover_pretransport_claim import validate_cutovers


class ClosedCutover(unittest.TestCase):
    def setUp(self):
        self.claim={'asset':'asset','attempt':'attempt','generation':3,'source_version':'version','deadline':100,'state':'active'}
        self.migration={'schema':'native-video-server-handoff-v1','old_writers_reaped':True,'new_host':'still-fawn','observed':20,'queue_sha256':'first'}
        self.closed={'schema':'video-coordinator-host-handoff-v1','old_writers_reaped':True,'source_host':'still-fawn','destination':'pumped-piglet.maas','observed':30,'queue_sha256':'second'}
    def test_requires_both_exact_sha_bound_closed_generations(self):
        archives=[[self.claim],[self.claim]];pins=['first','second']
        validate_cutovers(self.claim,10,self.migration,self.closed,archives,pins)
        for changed in ({**self.claim,'attempt':'other'},{**self.claim,'generation':4},
                        {**self.claim,'source_version':'replacement'},{**self.claim,'deadline':101}):
            with self.subTest(changed=changed),self.assertRaises(ValueError):validate_cutovers(changed,10,self.migration,self.closed,archives,pins)
        for old,new in ((self.migration|{'old_writers_reaped':False},self.closed),
                        (self.migration,self.closed|{'old_writers_reaped':False}),
                        (self.migration,self.closed|{'destination':'other'})):
            with self.assertRaises(ValueError):validate_cutovers(self.claim,10,old,new,archives,pins)
        for bad_archives,bad_pins in (([],pins),([[],[self.claim]],pins),(archives,['wrong','second'])):
            with self.assertRaises(ValueError):validate_cutovers(self.claim,10,self.migration,self.closed,bad_archives,bad_pins)
        with self.assertRaises(ValueError):validate_cutovers(self.claim,25,self.migration,self.closed,archives,pins)


if __name__=='__main__':unittest.main()
