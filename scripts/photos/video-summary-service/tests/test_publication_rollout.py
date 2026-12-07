"""Only an exact outdated native Job can be retired; DELETE carries preconditions."""
import copy
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from roll_publication_job import delete_options
import roll_publication_job as operator


class RolloutTests(unittest.TestCase):
    def test_native_multiple_json_documents_and_lists(self):
        cron = {'kind': 'CronJob', 'metadata': {'name': operator.CRON, 'namespace': 'video-summary'}}
        policy = {'kind': 'NetworkPolicy'}
        self.assertEqual(operator.rendered_cron(json.dumps(cron)+'\n'+json.dumps(policy)), cron)
        self.assertEqual(operator.rendered_cron(json.dumps({'items': [cron, policy]})), cron)
        for items in ([policy], [cron, cron]):
            with self.assertRaisesRegex(ValueError, 'expected_one_reviewed_cronjob'):
                operator.rendered_cron(json.dumps({'items': items}))

    def test_unmerged_pr_fails_before_any_native_action(self):
        with patch.object(operator.subprocess,'check_output',return_value=json.dumps({'state':'OPEN'})), \
             patch.object(operator.subprocess,'run') as native:
            with self.assertRaisesRegex(ValueError,'merged_master_pr_required'):
                operator.merged_release(1,'new')
            native.assert_not_called()

    def test_unreviewed_operator_or_digest_is_rejected(self):
        state=json.dumps({'state':'MERGED','baseRefName':'master','mergeCommit':{'oid':'a'*40}})
        source=Path(operator.__file__).read_bytes()
        for saved,manifest,error in ((b'wrong','image: new\nimage: new','operator_differs'),
                                     (source,'image: old\nimage: old','image_mismatch')):
            with patch.object(operator.subprocess,'check_output',side_effect=[state,saved,manifest]), \
                 patch.object(operator.subprocess,'run'):
                with self.assertRaisesRegex(ValueError,error):
                    operator.merged_release(1,'new')

    def setUp(self):
        def template(image):
            return {'metadata': {'labels': {'app': 'video-summary-publisher'}}, 'spec': {
                'containers': [{'name': 'publisher', 'image': image}],
                'initContainers': [{'name': 'private-config', 'image': image}]}}
        self.cron = {'metadata': {'uid': 'owner'}, 'spec': {'concurrencyPolicy': 'Forbid',
            'jobTemplate': {'spec': {'template': template('new')}}}}
        self.job = {'metadata': {'name': 'video-summary-publisher-123', 'uid': 'job-uid',
            'resourceVersion': '42', 'ownerReferences': [{'kind': 'CronJob', 'name': 'video-summary-publisher',
                'uid': 'owner', 'controller': True}]}, 'spec': {'template': template('old')}, 'status': {'active': 1}}

    def test_delete_is_bound_to_exact_native_identity(self):
        options = delete_options(self.cron, self.job, 'old', 'new')
        self.assertEqual(options['preconditions'], {'uid': 'job-uid', 'resourceVersion': '42'})
        self.assertEqual(options['propagationPolicy'], 'Foreground')

    def test_wrong_owner_current_image_completed_or_sidecar_is_rejected(self):
        for mutate in (lambda j: j['metadata']['ownerReferences'][0].update(uid='other'),
                       lambda j: j['spec']['template']['spec']['containers'][0].update(image='new'),
                       lambda j: j['status'].update(completionTime='done'),
                       lambda j: j['spec']['template']['spec']['containers'].append({'name': 'other', 'image': 'old'})):
            job = copy.deepcopy(self.job);mutate(job)
            with self.assertRaises(ValueError):
                delete_options(self.cron, job, 'old', 'new')

    def test_unapplied_or_suspended_replacement_is_rejected(self):
        with self.assertRaises(ValueError):
            delete_options(self.cron, self.job, 'old', 'unapplied')
        self.cron['spec']['suspend'] = True
        with self.assertRaises(ValueError):
            delete_options(self.cron, self.job, 'old', 'new')

    def test_terminating_scheduler_is_rejected(self):
        self.cron['metadata']['deletionTimestamp'] = 'now'
        with self.assertRaisesRegex(ValueError, 'native_scheduler_not_ready'):
            delete_options(self.cron, self.job, 'old', 'new')

    def test_reviewed_template_rejects_command_config_and_resource_drift(self):
        reviewed = copy.deepcopy(self.cron)
        spec = reviewed['spec']['jobTemplate']['spec']['template']['spec']
        spec['containers'][0].update(command=['python', '-m', 'publisher'],
            env=[{'name': 'PGSERVICEFILE', 'value': '/private/config'}],
            resources={'requests': {'cpu': '1', 'memory': '3Gi'}})
        for change in (lambda s: s['containers'][0].update(command=['false']),
                       lambda s: s['containers'][0].pop('env'),
                       lambda s: s['containers'][0]['resources'].update(requests={'cpu': '1'}),
                       lambda s: s.update(hostNetwork=True)):
            live = copy.deepcopy(reviewed)
            change(live['spec']['jobTemplate']['spec']['template']['spec'])
            with self.assertRaisesRegex(ValueError, 'live_template_differs'):
                operator.reviewed_template(live, reviewed)
        live = copy.deepcopy(reviewed)
        live['spec']['jobTemplate']['spec']['template']['spec']['dnsPolicy'] = 'ClusterFirst'
        operator.reviewed_template(live, reviewed)

    @unittest.skipUnless(shutil.which('kubectl'), 'kubectl required for native DELETE transport proof')
    def test_native_kubectl_forwards_delete_options_without_real_cluster(self):
        received = []
        class Handler(BaseHTTPRequestHandler):
            def do_DELETE(self):
                if self.headers.get('Transfer-Encoding') == 'chunked':
                    body=bytearray()
                    while True:
                        size=int(self.rfile.readline().strip().split(b';')[0],16)
                        if size == 0:
                            self.rfile.readline();break
                        body.extend(self.rfile.read(size));self.rfile.read(2)
                else:
                    body=self.rfile.read(int(self.headers.get('Content-Length','0')))
                received.append(json.loads(body))
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers()
                self.wfile.write(b'{"apiVersion":"v1","kind":"Status","status":"Success"}')
            def log_message(self,*args):
                pass
        server = HTTPServer(('127.0.0.1',0),Handler)
        thread = threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory)/'config'
                path.write_text(json.dumps({'apiVersion':'v1','kind':'Config','current-context':'fixture',
                    'clusters':[{'name':'fixture','cluster':{'server':f'http://127.0.0.1:{server.server_port}'}}],
                    'contexts':[{'name':'fixture','context':{'cluster':'fixture','user':'fixture'}}],
                    'users':[{'name':'fixture','user':{}}]}))
                options = delete_options(self.cron,self.job,'old','new')
                subprocess.run(['kubectl','--kubeconfig',str(path),'--request-timeout=5s','delete',
                    '--raw','/apis/batch/v1/namespaces/video-summary/jobs/fixture','-f','-'],
                    input=json.dumps(options),text=True,check=True,capture_output=True,timeout=10)
                self.assertEqual(received,[options])
        finally:
            server.shutdown();server.server_close();thread.join(timeout=5)


if __name__ == '__main__':
    unittest.main()
