import copy
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('recover',Path(__file__).with_name('recover.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Recovery(unittest.TestCase):
    def setUp(self):
        self.job={'state':'withheld','token':'t','asset':'a','version':'v','root':'/job','pid':123}
        self.receipt={'stop':'RuntimeError: extent_failed: OperationalError: database is locked','all_reaped':True,'supervisor_attempt':'t','cleanup_errors':[]}
        self.config={'supervisor_attempt':'t','preparation_single_asset':'a','preparation_job_root':'/job'}
        self.claim=('v','pending','released','released')
    def good(self,**kw):
        return m.eligible(kw.get('job',self.job),kw.get('receipt',self.receipt),kw.get('config',self.config),kw.get('claim',self.claim),kw.get('processes',[(1,0)]))
    def test_exact_closed_lock_failure_retries(self):self.assertTrue(self.good())
    def test_unrelated_error_stays_held(self):self.assertFalse(self.good(receipt={**self.receipt,'stop':'ValueError: source_changed'}))
    def test_active_or_changed_claim_stays_held(self):
        for claim in (None,('v','running','active','active'),('changed','pending','released','released')):self.assertFalse(self.good(claim=claim))
    def test_own_process_or_group_stays_held(self):
        for rows in ([(123,55)],[(456,123)]):self.assertFalse(self.good(processes=rows))
    def test_cleanup_identity_failures_stay_held(self):
        for delta in ({'all_reaped':False},{'supervisor_attempt':'other'},{'cleanup_errors':['failed']},{'reader_pid':55},{'metadata_pid':55},{'owner_channel_pid':55}):self.assertFalse(self.good(receipt={**self.receipt,**delta}))
    def test_config_cannot_borrow_other_job(self):
        for key in self.config:self.assertFalse(self.good(config={**self.config,key:'wrong'}))

if __name__=='__main__':unittest.main()
