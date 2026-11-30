"""Metric contract checks with synthetic state; no live services."""
import tempfile
from pathlib import Path
import unittest
from .report import render,METRIC_NAMES


class ReporterTests(unittest.TestCase):
    def sample(self,root):
        return {'observed':100,'inventory_observed':50,'queue_updated':60,'counts':{'blocked_source':3,'reused':1},'eligible':4,'source_seconds':20,'worker_state':'waiting_source_locality_allowance','diagnostic_new':2,'diagnostic_reused':1,'diagnostic_wall':10,'diagnostic_cpu':8,'diagnostic_peak_rss':1000,'diagnostic_end':70,'samples':5,'occurrences':9,'supported_poses':4,'motion_measured':2,'motion_unknown':7,'model_calls':12,'active_workers':0,'ten_root':str(root),'previous_trial':{'desired_workers':10,'error':'memory_guard','ended':80},'ten':{'observed':99,'started':90,'desired_workers':4,'partition_count':4,'unique_video_sources':1,'completed':1,'max_rss':2000,'stepdowns':[],'workers':[{'alive':False,'state':'complete'},{'alive':False,'state':'failed'},{'alive':True,'state':'joints'},{'alive':True,'state':'joints'}],'samples':[{'cpu_active_since_previous_sample':2,'cpu_busy_pct':75,'at':99}]}}
    def test_declarations_once_all_scopes(self):
        with tempfile.TemporaryDirectory() as tmp:text=render(self.sample(Path(tmp)))
        helps=[l.split()[2] for l in text.splitlines() if l.startswith('# HELP')]
        types=[l.split()[2] for l in text.splitlines() if l.startswith('# TYPE')]
        self.assertEqual(len(helps),len(set(helps)));self.assertEqual(helps,types)
        self.assertTrue(set(helps)<=set(METRIC_NAMES));self.assertIn('state="reused"} 1',text)
        self.assertNotIn('knowledge_index_video_eta_seconds',text)
    def test_stale_running_not_invented_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=self.sample(Path(tmp));d['ten']['observed']=0;text=render(d)
        self.assertNotIn('knowledge_index_video_active_workers{backend="mac-cpu",scope="cached_partition_trial"',text)
    def test_closed_has_zero_current_cpu_workers(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=self.sample(Path(tmp));d['ten']['all_reaped']=True
            for w in d['ten']['workers']:w['alive']=False
            text=render(d)
        self.assertIn('knowledge_index_video_trial_cpu_active_workers{backend="mac-cpu",scope="cached_partition_trial",stage="person_joint"} 0',text)
        self.assertIn('knowledge_index_video_trial_closed{backend="mac-cpu",scope="cached_partition_trial",stage="person_joint"} 1',text)
    def test_nonfinite_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=self.sample(Path(tmp));d['source_seconds']=float('nan')
            with self.assertRaises(ValueError):render(d)

if __name__=='__main__':unittest.main()
