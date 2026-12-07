"""The normal client and server cannot silently use a second host deployment."""
from io import BytesIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from video_summary_service import api, client


class SingleRuntimeTests(unittest.TestCase):
    def test_default_client_is_authenticated_kubernetes_https(self):
        with tempfile.TemporaryDirectory() as root:
            token=Path(root)/'consumer';token.write_text('synthetic-consumer')
            with patch.dict(os.environ,{'VIDEO_SUMMARY_TOKEN_FILE':str(token)},clear=True), \
                    patch.object(client.urllib.request,'urlopen',return_value=BytesIO(b'{"results":[]}')) as request:
                self.assertEqual(client.request('videos',video='example.mp4'),[])
                call=request.call_args.args[0]
                self.assertEqual(call.full_url,client.DEFAULT_URL+'/v1/videos?video=example.mp4')
                self.assertEqual(call.get_header('Authorization'),'Bearer synthetic-consumer')

    def test_missing_token_never_falls_back(self):
        with patch.dict(os.environ,{},clear=True),patch.object(client.urllib.request,'urlopen') as request:
            with self.assertRaisesRegex(RuntimeError,'fallback is retired'):client.request('videos',video='example')
            request.assert_not_called()

    def test_http_route_is_rejected(self):
        with patch.dict(os.environ,{'VIDEO_SUMMARY_URL':'http://localhost'},clear=True):
            with self.assertRaisesRegex(ValueError,'HTTPS'):client.request('videos',video='example')

    def test_old_systemd_environment_cannot_start_server(self):
        with patch.dict(os.environ,{'LISTEN_PID':str(os.getpid()),'LISTEN_FDS':'1'},clear=True):
            with self.assertRaisesRegex(SystemExit,'host socket serving is retired'):api.main()

    def test_installer_entrypoints_are_non_operational(self):
        root=Path(__file__).resolve().parents[1]
        for name in ('deploy.py','install_release.py'):
            with self.subTest(name=name),self.assertRaisesRegex(SystemExit,'Host deployment is retired'):
                exec(compile((root/name).read_text(),name,'exec'),{})


if __name__=='__main__':unittest.main()
