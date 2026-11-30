"""Metric contract checks with synthetic state; no live services."""
import tempfile
from contextlib import closing
import json
import hashlib
import sqlite3
from pathlib import Path
import unittest
from .report import render,METRIC_NAMES,verified_extent,snapshot,household_activity


class ReporterTests(unittest.TestCase):
    def test_household_actual_activity_freshness(self):
        p={'workers':[{'alive':True},{'alive':False}],'observed':100}
        self.assertEqual(household_activity(p,110),1)
        self.assertIsNone(household_activity(p,131))
        self.assertIsNone(household_activity(None,110))
        p['all_reaped']=True
        with self.assertRaisesRegex(ValueError,'reaped_worker_conflict'):household_activity(p,140)
        p['workers'][0]['alive']=False
        self.assertEqual(household_activity(p,140),0)
        with tempfile.TemporaryDirectory() as tmp:
            d=self.sample(Path(tmp));d['active_workers']=None;d['counts']['running']=2;text=render(d)
        self.assertNotIn('knowledge_index_video_active_workers{backend="mac-cpu",scope="household_library"',text)
        self.assertIn('stage="temporal_evidence",state="running"} 2',text)
    def sample(self,root):
        return {'trial_verified_seconds':29,'observed':100,'inventory_observed':50,'queue_updated':60,'counts':{'blocked_source':3,'reused':1},'eligible':4,'source_seconds':20,'worker_state':'waiting_source_locality_allowance','diagnostic_new':2,'diagnostic_reused':1,'diagnostic_wall':10,'diagnostic_cpu':8,'diagnostic_peak_rss':1000,'diagnostic_end':70,'samples':5,'occurrences':9,'supported_poses':4,'motion_measured':2,'motion_unknown':7,'model_calls':12,'active_workers':0,'ten_root':str(root),'previous_trial':{'desired_workers':10,'error':'memory_guard','ended':80},'ten':{'observed':99,'started':90,'desired_workers':4,'partition_count':4,'unique_video_sources':1,'completed':1,'max_rss':2000,'stepdowns':[],'workers':[{'alive':False,'state':'complete'},{'alive':False,'state':'failed'},{'alive':True,'state':'joints'},{'alive':True,'state':'joints'}],'samples':[{'cpu_active_since_previous_sample':2,'cpu_busy_pct':75,'at':99}]}}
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
        self.assertNotIn('knowledge_index_video_trial_cpu_active_workers{',text)
        self.assertNotIn('stage="person_joint",state="running"}',text)
    def test_closed_has_zero_current_cpu_workers(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=self.sample(Path(tmp));d['ten']['all_reaped']=True
            for w in d['ten']['workers']:w['alive']=False
            text=render(d)
        self.assertIn('knowledge_index_video_trial_cpu_active_workers{backend="mac-cpu",scope="cached_partition_trial",stage="person_joint"} 0',text)
        self.assertIn('knowledge_index_video_trial_closed{backend="mac-cpu",scope="cached_partition_trial",stage="person_joint"} 1',text)
    def test_verified_intervals_union_and_source_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);jobs=[]
            for i,extent in enumerate(([0,10],[5,15])):
                folder=root/f'partition-{i}';folder.mkdir();payload={'source_sha256':'A','samples':[{'time':6}]}
                manifest=folder/'evidence.json';manifest.write_text(json.dumps({'payload':payload,'sha256':hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()}))
                job={'partition':i,'asset':'asset','source_sha256':'A','extent':extent};jobs.append(job)
                (folder/'result.json').write_text(json.dumps({**job,'joints':{'manifest':str(manifest)}}))
            (root/'queue.json').write_text(json.dumps({'partitions':jobs}))
            self.assertEqual(verified_extent(root,2),15)
            jobs[1]['source_sha256']='B';(root/'queue.json').write_text(json.dumps({'partitions':jobs}))
            with self.assertRaisesRegex(ValueError,'trial_result_binding'):verified_extent(root,2)
    def test_index_must_bind_diagnostic_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);queue=root/'queue.sqlite3';index=root/'index.sqlite3'
            with closing(sqlite3.connect(queue)) as db,db:
                db.executescript("CREATE TABLE jobs(state TEXT,duration_ms INTEGER);INSERT INTO jobs VALUES('reused',1000);CREATE TABLE metadata(key TEXT,value TEXT);")
            with closing(sqlite3.connect(index)) as db,db:
                db.executescript("CREATE TABLE observations(pose INTEGER,wrist_speed REAL);INSERT INTO observations VALUES(1,1);CREATE TABLE partitions(asset TEXT,source_version TEXT,evidence_key TEXT,payload_digest TEXT,samples INTEGER);INSERT INTO partitions VALUES('asset','wrong','key','wrong',1);")
            payload={'source_sha256':'A','key':'key'};digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
            manifest=root/'evidence.json';manifest.write_text(json.dumps({'payload':payload,'sha256':digest}))
            receipt=root/'receipt.json';receipt.write_text(json.dumps({'state':'complete','all_children_reaped':True,'completed':[{'asset':'asset','source_sha256':'A','manifest':str(manifest)}]}))
            with self.assertRaisesRegex(ValueError,'diagnostic_index_receipt_binding'):snapshot({'queue':str(queue),'index':str(index),'joint_receipt':str(receipt)})
    def test_nonfinite_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=self.sample(Path(tmp));d['source_seconds']=float('nan')
            with self.assertRaises(ValueError):render(d)

if __name__=='__main__':unittest.main()


def test_real_exclusive_queue_lock_preserves_independent_native_fields(tmp_path):
    import json
    import sqlite3
    import time
    from .report import snapshot,render
    queue=tmp_path/'queue.sqlite3'
    owner=sqlite3.connect(queue)
    try:
        owner.execute('CREATE TABLE jobs(state TEXT)');owner.commit()
        owner.execute('BEGIN EXCLUSIVE')
        observed=time.time()
        progress=tmp_path/'consumer.json';progress.write_text(json.dumps({
            'observed':observed,'phase':'extracting','workers':[{'alive':True}],
            'flow_scope':'coordinator_owned_jobs','runnable_state':'known','runnable_observed':observed,'runnable_chunks':0,
            'publication_observed':observed,'publication_state':'idle','publication_workers':[],
            'publication_pending_state':'known','publication_pending_observed':observed,'publication_pending_outputs':0,
            'publication_queue':dict.fromkeys(('queued','publishing','retry_wait','held_recovery'),0)}))
        source=tmp_path/'source.json';source.write_text(json.dumps({'role':'source-preparation','observed':observed,
            'phase':'preparing_independent_sources','active_workers':3,'ready_observed':observed,
            'ready_claimable_sources':0,'held_ready_sources':0,'claimed_checkpoint_sources':2}))
        data=snapshot({'queue':str(queue),'household_progress':str(progress),'flow_preparation_progress':str(source)})
        assert data['queue_fault']=='queue_read_locked' and not data['queue_available']
        text=render(data)
        assert 'knowledge_index_video_items{' not in text
        assert 'knowledge_index_video_eligible{' not in text
        assert 'knowledge_index_video_saved_outputs_per_second{' not in text
        assert 'reason="queue_read_locked"' in text
        assert 'component="compute",kind="active_processes",node="mac-cpu",scope="household_library",stage="temporal_evidence"} 1' in text
        assert 'component="preparation",kind="active_processes",node="library",scope="household_library",stage="temporal_evidence"} 3' in text
        assert 'component="publication_queue",kind="pending_outputs",node="mac-cpu",scope="household_library",stage="temporal_evidence"} 0' in text
        assert 'knowledge_index_video_exporter_timestamp_seconds{' in text
    finally:
        owner.rollback();owner.close()


def test_queue_schema_or_authorization_failures_are_not_reclassified_as_lock(tmp_path):
    import sqlite3
    import pytest
    from .report import snapshot
    path=tmp_path/'not-the-queue.sqlite3'
    with sqlite3.connect(path):pass
    with pytest.raises(sqlite3.OperationalError,match='no such table'):
        snapshot({'queue':str(path)})


def test_report_completion_is_after_native_capture_not_before_read(tmp_path,monkeypatch):
    from . import report
    path=tmp_path/'progress.json';path.write_text(json.dumps({'observed':149,'phase':'extracting','workers':[{'alive':True}]}))
    ticks=iter([148,150])
    monkeypatch.setattr(report.time,'time',lambda:next(ticks,150))
    data=report.independent_snapshot({'household_progress':str(path)},'queue_read_locked')
    native=data['flow']['compute','mac-cpu']
    assert data['queue_attempted']==148
    assert data['observed']==150>=native['captured']==150>=native['observed']==149
    assert native['reason']=='fresh' and data['active_workers']==1
