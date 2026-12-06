"""Exercise private transport and source-bound receipt failure behavior."""
import hashlib
from http.client import HTTPConnection
from http.server import HTTPServer
import json
import os
import threading
import unittest
from unittest.mock import patch
from video_summary_service import api, reader, photos, receipts, immich

class KubernetesTest(unittest.TestCase):
    def test_authenticated_tcp_transport(self):
        with HTTPServer(('127.0.0.1',0),api.Handler) as server:
            server.bearer='test-consumer-'*4
            with patch.object(api,'query_catalog',return_value=[]) as query:
                for target,auth,status in [('/healthz',None,200),('/v1/catalog',None,401),('/v1/catalog','Bearer wrong',401),('/v1/catalog','Bearer '+server.bearer,200)]:
                    thread=threading.Thread(target=server.handle_request);thread.start()
                    request=HTTPConnection(*server.server_address,timeout=2)
                    request.request('GET',target,headers={'Authorization':auth} if auth else {})
                    response=request.getresponse();response.read()
                    self.assertEqual(response.status,status)
                    request.close();thread.join(3)
                query.assert_called_once()

    def test_packet_hash_and_source_binding(self):
        identity={'asset':'synthetic','source_version':'version','source_sha256':'source','binding_digest':'binding'}
        raw=json.dumps({**identity,'panels':[],'context':{'recorded':True}}).encode()
        spec={'path':'/var/lib/household-video/coordinator-v1/test.json','sha256':hashlib.sha256(raw).hexdigest()}
        with patch.dict(os.environ,VIDEO_SUMMARY_RECEIPTS='postgres'):
            with patch.object(receipts,'preparation_bytes',return_value=raw):
                self.assertEqual(reader.saved_packet(spec,identity)['status'],'verified')
                self.assertEqual(reader.saved_packet(spec,{**identity,'source_version':'other'})['status'],'saved_packet_binding_mismatch')
                self.assertEqual(reader.saved_packet({**spec,'sha256':'wrong'},identity)['status'],'saved_packet_binding_mismatch')
            with patch.object(receipts,'preparation_bytes',side_effect=FileNotFoundError):
                self.assertEqual(reader.saved_packet(spec,identity),{'status':'saved_packet_unavailable'})
            self.assertEqual(reader.saved_packet({**spec,'path':'/etc/passwd'},identity),{'status':'unrecognized_saved_path'})

    def test_photos_never_execute_host_commands(self):
        with patch.dict(os.environ,VIDEO_SUMMARY_RECEIPTS='postgres'),patch.object(photos.subprocess,'run') as run:
            with patch.object(receipts,'photos',return_value={'frame_photos':[]}) as read:
                self.assertEqual(photos.completed_photos('synthetic'),{'frame_photos':[]})
                read.assert_called_once_with('synthetic')
            run.assert_not_called()

    def test_immich_failure_availability(self):
        item={'asset':'01234567-89ab-4def-8000-0123456789ab','linked_keyframes':[]}
        with patch.object(immich,'records',side_effect=immich.psycopg.OperationalError):
            immich.enrich([item])
        self.assertEqual(item['immich_saved_context']['status'],'read_unavailable')
