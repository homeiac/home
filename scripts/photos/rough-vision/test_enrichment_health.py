"""Ensure errors, missing telemetry and task units cannot look like healthy work."""
import unittest
from monitor_enrichment import metrics
from generate_health_dashboard import dashboard

class HealthTests(unittest.TestCase):
    def test_failed_read_does_not_publish_healthy_queue(self):
        value=metrics({'observed':100,'up':False})
        self.assertIn('video_enrichment_health_up{} 0',value)
        self.assertNotIn('health_tasks',value)

    def test_error_counts_and_host_uncertainty_are_preserved(self):
        value=metrics({'observed':100,'up':True,'groups':[
            ('general-test','general_chunk','running',3,80,99,1,2),
            ('general-test','general_chunk','complete',4,70,95,0,0)],
            'sources':[('general-test','running',1)],'mac_reuse':[('general-test',1)],
            'owners':[('general-test','general_chunk','worker',None,2,99)]})
        self.assertIn('stage="general_chunk"} 1',value)
        self.assertIn('video_enrichment_health_worker_errors{profile="general-test",stage="general_chunk"} 2',value)
        self.assertIn('physical_host="unknown"',value)
        self.assertIn('video_enrichment_health_videos{profile="general-test",state="running"} 1',value)
        self.assertIn('video_enrichment_health_videos_using_mac_pose{physical_host="Mac",profile="general-test"} 1',value)

    def test_queue_panels_are_withheld_when_monitor_stale(self):
        view=dashboard()
        for panel in view['panels'][1:8]:
            for target in panel['targets']:
                self.assertIn('time()-120',target['expr'])
                self.assertIn('time()+5',target['expr'])
                self.assertIn('health_up',target['expr'])
        self.assertEqual(len({p['id'] for p in view['panels']}),len(view['panels']))
        hosts = next(p for p in view['panels'] if p['id'] == 8)
        self.assertEqual(hosts['type'], 'table')
        self.assertIn('Live task claims', hosts['targets'][0]['expr'])
        self.assertIn('Videos using saved Mac poses', hosts['targets'][0]['expr'])

if __name__=='__main__':unittest.main()
