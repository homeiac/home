"""Ensure errors, missing telemetry and task units cannot look like healthy work."""
from pathlib import Path
import importlib.util
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit
from monitor_enrichment import metrics
from generate_health_dashboard import dashboard
from library_pipeline import CURRENT_ETA_SOURCE, EDGES, NODES, PROFILE, add, eta_query
from generate_video_face_backfill_dashboard import CURRENT_SOURCE, dashboard as face_dashboard

class HealthTests(unittest.TestCase):
    def test_failed_read_does_not_publish_healthy_queue(self):
        value=metrics({'observed':100,'up':False})
        self.assertIn('video_enrichment_health_up{} 0',value)
        self.assertNotIn('health_tasks',value)

    def test_detail_timeout_can_keep_an_independently_read_queue(self):
        value = metrics({'observed':100,'up':False,'queue_observed':103,
                         'sources':[(PROFILE,'complete',17)]})
        self.assertIn('video_enrichment_health_up{} 0',value)
        self.assertIn('video_enrichment_health_queue_up{} 1',value)
        self.assertIn('video_enrichment_health_queue_observed_timestamp_seconds{} 103',value)
        self.assertIn(f'video_enrichment_health_videos{{profile="{PROFILE}",state="complete"}} 17',value)
        self.assertNotIn('videos_saved_by_host',value)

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

    def test_library_graph_and_hosts_do_not_select_a_trace(self):
        def stat(panel_id, title, targets, x, y, w, h, kind, **kwargs):
            return {'id':panel_id,'title':title,'targets':[{'expr':e} for e,_ in targets],'gridPos':{'y':y},
                    'fieldConfig':{'defaults':{'custom':{}}}}

        view = {'panels': [], 'templating': {'list': [{'name':'rough_trace_id'}]}}
        add(view, stat)
        host, graph = (next(panel for panel in view['panels'] if panel['id'] == i)
                       for i in (24206, 24207))
        for target in [*host['targets'], *graph['targets']]:
            self.assertIn(PROFILE, target['expr'])
            self.assertNotIn('$', target['expr'])
            self.assertNotIn('trace_id', target['expr'])
        self.assertEqual(graph['type'], 'nodeGraph')
        nodes = dict(NODES)
        self.assertTrue(all(a in nodes and b in nodes for a, b in EDGES))
        chart = next(p for p in view['panels'] if p['id'] == 24208)
        self.assertEqual({o['matcher']['options'] for o in chart['fieldConfig']['overrides']},
                         {'Mac','Piglet','Still-Fawn'})

    def test_library_drain_eta_is_first_and_uses_fresh_unique_video_counts(self):
        def stat(panel_id, title, targets, x, y, w, h, kind, **kwargs):
            return {'id': panel_id, 'title': title, 'targets': [{'expr': expr} for expr, _ in targets],
                    'gridPos': {'x': x, 'y': y, 'w': w}, 'fieldConfig': {'defaults': {'custom': {}}}}

        for detail in (False, True):
            view = add({'panels': []}, stat, detail=detail)
            eta = view['panels'][1]
            self.assertEqual(eta['id'], 24212)
            self.assertEqual(eta['datasource'], CURRENT_ETA_SOURCE)
            self.assertEqual(eta['targets'][0]['datasource'], CURRENT_ETA_SOURCE)
            self.assertTrue(eta['targets'][0]['instant'])
            self.assertFalse(eta['targets'][0]['range'])
            self.assertFalse(any(p.get('datasource') == CURRENT_ETA_SOURCE for p in view['panels'][2:]))
            self.assertEqual(eta['gridPos'], {'x': 0, 'y': 1, 'w': 4})
            top = [panel for panel in view['panels'] if panel['gridPos']['y'] == 1]
            self.assertEqual([x for panel in top for x in range(
                panel['gridPos']['x'], panel['gridPos']['x'] + panel['gridPos']['w'])], list(range(24)))
            query = eta['targets'][0]['expr']
            self.assertIn('state=~"pending|running"', query)
            self.assertIn('state="complete"} offset 15m', query)
            self.assertIn('time()-900-120', query)
            self.assertIn('time()-120', query)
            self.assertIn('health_queue_up', query)
            self.assertIn('> 0', query)
            self.assertNotIn('tasks_saved_per_minute', query)

    def test_eta_endpoint_ignores_picker_timestamp_and_rejects_other_queries(self):
        assets = (Path(__file__).resolve().parents[3] /
                  'gitops/clusters/homelab/apps/photo-enrichment/library-eta')
        self.assertEqual((assets / 'eta.promql').read_text().strip(), eta_query())
        spec = importlib.util.spec_from_file_location('eta_endpoint', assets / 'query_endpoint.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        handler = object.__new__(module.endpoint('http://prometheus:9090', eta_query()))
        with patch.object(module, 'urlopen') as upstream, patch.object(handler, 'send_json') as send:
            result = upstream.return_value.__enter__.return_value
            result.status = 200
            result.read.return_value = b'{"status":"success"}'
            for historical_end in ('1630000000', '1700000000'):
                params = urlencode({'query': eta_query(), 'time': historical_end})
                handler.path = f'/api/v1/query?{params}'
                handler.do_GET()
                send.assert_called_with(200, b'{"status":"success"}')
            handler.path = '/api/v1/query?query=up'
            handler.do_GET()
            self.assertEqual(send.call_args.args[0], 400)
            handler.path = '/api/v1/query_range'
            handler.do_GET()
            self.assertEqual(send.call_args.args[0], 404)
            self.assertEqual(upstream.call_count, 2)
            for request in upstream.call_args_list:
                url = urlsplit(request.args[0])
                self.assertEqual(url.path, '/api/v1/query')
                self.assertEqual(parse_qs(url.query), {'query': [eta_query()], 'timeout': ['5s']})

    def test_face_executive_panels_use_allowlisted_current_time_queries(self):
        assets = (Path(__file__).resolve().parents[3] /
                  'gitops/clusters/homelab/apps/photo-enrichment/library-eta')
        panels = face_dashboard()['panels']
        live = [panel for panel in panels if panel.get('datasource') == CURRENT_SOURCE]
        self.assertEqual([panel['id'] for panel in live], [2,3,4,5,6,7,14])
        queries = tuple(panel['targets'][0]['expr'] for panel in live)
        self.assertEqual(tuple((assets / 'face-backfill-live.promql').read_text().splitlines()), queries)
        self.assertIn('vector(-1)', queries[0])
        self.assertNotIn('time()', queries[3])
        self.assertTrue(all(panel['targets'][0]['instant'] for panel in live))
        self.assertTrue(all(panel['targets'][0]['range'] for panel in panels if panel['type']=='timeseries'))
        spec = importlib.util.spec_from_file_location('eta_endpoint', assets / 'query_endpoint.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        handler = object.__new__(module.endpoint('http://prometheus:9090', eta_query(), queries))
        with patch.object(module, 'urlopen') as upstream, patch.object(handler, 'send_json'):
            response = upstream.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b'{"status":"success"}'
            handler.path = '/api/v1/query?' + urlencode({'query': queries[0], 'time': '1630000000'})
            handler.do_GET()
            self.assertEqual(parse_qs(urlsplit(upstream.call_args.args[0]).query),
                             {'query': [queries[0]], 'timeout': ['5s']})


if __name__=='__main__':unittest.main()
