"""Counterexamples for dashboard accounting, freshness and backend attribution."""
import json
from pathlib import Path
import tempfile
import unittest
import sys
from generate_video_backfill_dashboard import dashboard
from install_video_backfill_monitor import INSTALL
from monitor_video_backfill import estimate_eta,metrics,prometheus_label,receipt_snapshot,summarize,merge_preflights
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'perf'))
from dashboard_layout import check_layout


class BackfillDashboardTests(unittest.TestCase):
    def test_fleet_eta_deduplicates_hosts_and_uses_pg_skip_clock(self):
        receipts={'descriptions':{str(i):'pending' for i in range(8)},
                  'resolved_at':{},'faces':{},'last_progress':0}
        skips=[('0','complete',500,None,True,{'status':'skipped_no_saved_location'}),
               ('1','complete',850,None,True,{'status':'skipped_no_saved_location'})]
        merge_preflights(receipts,skips+skips,1000)
        tasks=[(str(i),'general_video','complete',host,900+i,None,True,True,'video')
               for i,host in ((2,'Mac'),(3,'Piglet'),(4,'Mac'))]
        report=summarize({'profile':'test','backend':'Piglet','backends':['Mac','Piglet']},receipts,tasks+tasks,1000)
        self.assertEqual(report['states']['refreshed'],3)
        self.assertEqual(report['states']['skipped'],2)
        self.assertEqual(report['eta']['recent_resolved'],5)
        self.assertEqual(report['eta']['seconds'],540)
        self.assertEqual(sum(r['saved'] for r in report['backends'] if r['stage']=='general_video'),3)

    def test_changed_preflight_source_cannot_be_a_skip(self):
        receipts={'descriptions':{'a':'pending'},'resolved_at':{},'last_progress':0}
        merge_preflights(receipts,[('a','complete',900,None,False,{'status':'skipped_no_saved_location'})],1000)
        self.assertEqual(receipts['descriptions']['a'],'needs_review')
        self.assertEqual(receipts['resolved_at'],{})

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

    def test_eta_label_is_valid_utf8_prometheus_text_not_json_escaping(self):
        self.assertEqual(prometheus_label('ready · "quoted"\\path\nnext'),
                         r'"ready · \"quoted\"\\path\nnext"')
        report=summarize(self.config(),self.receipts(),[],1000)
        report['eta'].update(seconds=60,reason='Runnable queue · held excluded')
        text=metrics(report)
        self.assertIn('reason="Runnable queue · held excluded"} 60',text)
        self.assertNotIn('\\u00b7',text)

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
        self.assertEqual(panels[1]['title'],'Backfill ETA')
        self.assertEqual(check_layout(dashboard(),panels[0]['title'])['status'],'pass')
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

    def test_eta_uses_candidate_resolution_and_preserves_unknown_states(self):
        states={'pending':96,'in_progress':4,'needs_review':0}
        times=[700,750,800,850,900,950]
        self.assertEqual(estimate_eta(states,times,1000)['seconds'],15000)
        self.assertIsNone(estimate_eta(states,[],1000)['seconds'])
        self.assertEqual(estimate_eta(states,[999]*6,1000)['reason'],'Warming up')
        held=estimate_eta({**states,'needs_review':1},times,1000)
        self.assertEqual(held['seconds'],15000)
        self.assertEqual((held['remaining'],held['held'],held['total_remaining']),(100,1,101))
        self.assertEqual(held['reason'],'Runnable queue · held excluded')
        drained=estimate_eta({'pending':0,'in_progress':0,'needs_review':1},[],1000)
        self.assertEqual(drained['seconds'],0)
        self.assertEqual(drained['reason'],'Queue drained · held remain')
        self.assertEqual(estimate_eta({k:0 for k in states},[],1000)['seconds'],0)
        self.assertEqual(estimate_eta(states,[1100]*8,1000)['reason'],'No recent progress')

    def test_eta_counts_each_candidate_once_and_never_counts_chunks(self):
        receipts={'descriptions':{'a':'complete','b':'skipped_no_saved_location','c':'in_progress'},
                  'resolved_at':{'a':995,'b':990},'faces':{},'last_progress':995}
        video=('a','general_video','complete','Piglet',980,None,True,True,'video')
        chunk=('c','general_chunk','complete','Piglet',985,None,True,True,'clip')
        result=summarize(self.config(),receipts,[video,video,chunk],1000)
        self.assertEqual(result['eta']['recent_resolved'],2)
        self.assertEqual(result['eta']['remaining'],1)

    def test_installer_uses_separate_read_only_observer(self):
        compile(INSTALL,'installer','exec')
        self.assertIn("unit='video-backfill-health'",INSTALL)
        self.assertIn("'backfill-config.json'",INSTALL)
        self.assertNotIn('systemctl\',\'restart',INSTALL)
        self.assertNotIn("root/'monitor_enrichment.py'",INSTALL)


if __name__=='__main__':unittest.main()
