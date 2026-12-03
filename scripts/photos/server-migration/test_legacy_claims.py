"""Failed legacy recovery cannot retire a replacement, sibling or accepted job."""
import copy
import json
import sqlite3
import unittest
from recover_legacy_claims import release_exact,validate_binding,validate_identity,validate_current_failure,BACKEND,BACKENDS

class LegacyTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.executescript('CREATE TABLE temporal_attempts(attempt,state,cleanup_json); CREATE TABLE temporal_claims(asset,attempt,generation,source_version,deadline,state); CREATE TABLE jobs(asset,state,source_version); CREATE TABLE temporal_index_outbox(asset);')
        self.claim=dict(asset='asset',attempt='attempt',generation=2,source_version='version',deadline=10)
        self.db.execute('INSERT INTO temporal_attempts VALUES(?,?,?)',('attempt','active',None))
        self.db.execute('INSERT INTO temporal_claims VALUES(?,?,?,?,?,?)',(*self.claim.values(),'active'))
        self.db.execute('INSERT INTO jobs VALUES(?,?,?)',('asset','running','version'));self.db.commit()
        self.proof={'all_reaped':True,'remaining_pids':[],'return_absent':True}

    def test_release_is_atomic_and_replay_does_not_reset_new_claim(self):
        with self.db:self.assertTrue(release_exact(self.db,self.claim,self.proof))
        self.assertEqual(('pending',),self.db.execute('SELECT state FROM jobs').fetchone())
        self.db.execute("UPDATE temporal_claims SET attempt='replacement',state='active'")
        self.db.execute("UPDATE jobs SET state='running'")
        with self.db:self.assertFalse(release_exact(self.db,self.claim,self.proof))
        self.assertEqual(('running',),self.db.execute('SELECT state FROM jobs').fetchone())

    def test_changed_sibling_accepted_and_unproven_cleanup_reject(self):
        for edit in ("UPDATE temporal_claims SET generation=3", "INSERT INTO temporal_claims VALUES('other','attempt',2,'version',10,'active')", "INSERT INTO temporal_index_outbox VALUES('asset')"):
            self.db.execute('SAVEPOINT case_start');self.db.execute(edit)
            with self.assertRaises(ValueError):release_exact(self.db,self.claim,self.proof)
            self.db.execute('ROLLBACK TO case_start');self.db.execute('RELEASE case_start')
        with self.assertRaises(ValueError):release_exact(self.db,self.claim,{**self.proof,'return_absent':False})
        self.assertEqual(('running',),self.db.execute('SELECT state FROM jobs').fetchone())

    def test_request_and_positive_failure_are_required(self):
        run='a'*32;request={'schema':'household-temporal-remote-v1','backend':BACKEND}
        identity={'run_id':run,'request_sha256':'pin','root':'/var/tmp/evidence-job-'+run,'unit':'evidence-job-'+run}
        failure={**identity,'return_collected':False,'runtime_phase':{'phase':'actual_video_exited','exit':1},'after':{'MainPID':'0','ActiveState':'failed'}}
        validate_binding(request,identity,failure,'pin')
        for changed in ({**failure,'request_sha256':'other'}, {**failure,'runtime_phase':{'phase':'actual_video_exited','exit':0}}, {**failure,'return_collected':True}, {**failure,'after':{'MainPID':'100','ActiveState':'active'}}):
            with self.assertRaises(ValueError):validate_binding(request,identity,changed,'pin')

    def test_each_selected_legacy_backend_needs_matching_identity_and_fresh_failure(self):
        run='b'*32
        identity={'run_id':run,'request_sha256':'pin','root':'/var/tmp/evidence-job-'+run,'unit':'evidence-job-'+run}
        cleanup={**self.proof,'run_id':run,'request_sha256':'pin','runtime':{'phase':'actual_video_exited','exit':1}}
        for backend in BACKENDS:
            validate_identity({'schema':'household-temporal-remote-v1','backend':backend},identity,'pin',backend)
            validate_current_failure(cleanup,identity,'pin')
        for changes in ({'run_id':'c'*32},{'request_sha256':'other'},{'remaining_pids':[42]},{'return_absent':False},{'runtime':{'phase':'actual_video_exited','exit':0}}):
            with self.assertRaises(ValueError):validate_current_failure({**cleanup,**changes},identity,'pin')
        with self.assertRaises(ValueError):validate_identity({'schema':'household-temporal-remote-v1','backend':BACKENDS[1]},identity,'pin',BACKEND)
        with self.assertRaises(ValueError):validate_identity({'schema':'household-temporal-remote-v1','backend':'other'},identity,'pin','other')

if __name__=='__main__':unittest.main()
