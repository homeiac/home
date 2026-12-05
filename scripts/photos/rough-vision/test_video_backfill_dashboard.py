"""Counterexamples for dashboard accounting, freshness and backend attribution."""
import json
from pathlib import Path
import tempfile
import unittest
from generate_video_backfill_dashboard import dashboard
from install_video_backfill_monitor import INSTALL
from monitor_video_backfill import metrics,receipt_snapshot,summarize


class BackfillDashboardTests(unittest.TestCase):
    def config(self):return {'profile':'test','backend':'Piglet'}

    def receipts(self):return {'descriptions':{'a':'complete','b':'skipped_no_saved_location',
        'c':'pending','d':'in_progress'},'faces':{},'last_progress':95}

    def test_no_credit_without_source_current_publication(self):
        tasks=[('a','general_video','complete','Piglet',99,None,False,True,'video'),
               ('d','general_chunk','complete','Mac',99,None,True,True,'clip-1')]
        value=summarize(self.config(),self.receipts(),tasks,100)
        self.assertEqual(value['states'],dict(refreshed=0,skipped=1,pending=1,in_progress=1,needs_review=1))
        self.assertEqual(sum(r['saved'] for r in value['backends'] if r['stage']=='general_video'),0)
        self.assertEqual(sum(r['saved'] for r in value['backends'] if r['stage']=='general_chunk'),1)

    def test_completion_is_counted_once_and_unknown_backend_is_retained(self):
        task=('a','general_video','complete','unknown',99,None,True,True,'video')
        value=summarize(self.config(),self.receipts(),[task,task],100)
        self.assertEqual(value['states']['refreshed'],1)
        row=next(r for r in value['backends'] if r['backend']=='unknown' and r['stage']=='general_video')
        self.assertEqual(row['saved'],1)
        self.assertAlmostEqual(row['saved_per_minute'],1/15)
        self.assertNotIn('a', [v for r in value['backends'] for v in r.values()])

    def test_expired_claim_is_review_not_active(self):
        value=summarize(self.config(),self.receipts(),[
            ('d','general_chunk','running','Piglet',99,99,True,False,'clip-1')],100)
        self.assertEqual(value['states']['needs_review'],2)
        self.assertEqual(sum(r['active_claims'] for r in value['backends']),0)

    def test_failed_read_cannot_emit_a_healthy_zero(self):
        text=metrics({'up':False,'observed':100,'profile':'test'})
        self.assertIn('video_backfill_up{profile="test"} 0',text)
        self.assertNotIn('video_backfill_videos',text)

    def test_manifest_limits_receipts_and_keyframes(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'faces/a';folder.mkdir(parents=True)
            (folder/'after-visibility.json').write_text(json.dumps({'asset':'a','frames':[
                {'id':'approved','visibility':'timeline'},{'id':'other','visibility':'timeline'}]}))
            (folder/'recognition-jobs.json').write_text(json.dumps({'error':'queue_unavailable'}))
            (folder/'identity-sync.json').write_text('{}')
            value=receipt_snapshot(root,{'description_candidates':[
                {'asset':'a','whole_video_saved':True,'scopes_without_gps_adapter':['video']},
                {'asset':'b','whole_video_saved':False,'scopes_without_gps_adapter':['clip']}],
                'face_candidates':[{'asset':'a','frame_assets':['approved']}]})
            self.assertEqual(value['descriptions'],{'a':'pending'})
            self.assertEqual(value['faces']['repaired_frames'],1)
            self.assertEqual(value['faces']['submitted_videos'],0)
            self.assertEqual(value['faces']['synced_videos'],0)

    def test_six_cards_two_backend_graphs_and_freshness(self):
        panels=dashboard()['panels']
        for i,p in enumerate(panels[1:7]):
            self.assertEqual((p['type'],p['gridPos']),('stat',{'x':i*4,'y':1,'w':4,'h':4}))
        for i,p in enumerate(panels[7:9]):
            self.assertEqual((p['type'],p['gridPos']),('timeseries',{'x':i*12,'y':5,'w':12,'h':8}))
            self.assertIn('backend',p['targets'][0]['expr'])
            self.assertFalse(p['fieldConfig']['defaults']['custom']['spanNulls'])
        for p in panels:
            for target in p.get('targets',[]):
                if p['title']=='Observation age':continue
                self.assertIn('time()-120',target['expr'])
                self.assertIn('video_backfill_up',target['expr'])
        self.assertEqual(len(panels),len({p['id'] for p in panels}))

    def test_installer_uses_separate_read_only_observer(self):
        compile(INSTALL,'installer','exec')
        self.assertIn("unit='video-backfill-health'",INSTALL)
        self.assertIn("'backfill-config.json'",INSTALL)
        self.assertNotIn('systemctl\',\'restart',INSTALL)
        self.assertNotIn("root/'monitor_enrichment.py'",INSTALL)


if __name__=='__main__':unittest.main()
