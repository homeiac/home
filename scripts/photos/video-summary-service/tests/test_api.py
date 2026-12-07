"""Exercise the API over the same Unix HTTP transport used on Piglet."""

from http import HTTPStatus
from http.client import HTTPConnection
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from video_summary_service import api


class LocalConnection(HTTPConnection):
    def __init__(self, path: str):
        super().__init__("localhost", timeout=2)
        self.path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


class ApiTest(unittest.TestCase):
    def test_highlight_auth_and_private_download_headers(self) -> None:
        from video_summary_service.highlight_api import Artifact
        with tempfile.TemporaryDirectory(dir='/tmp') as root:
            path = str(Path(root) / 'test.sock')
            with api.LocalServer(path, api.Handler) as server:
                server.bearer = 'test-only'
                for authorized in (False, True):
                    with patch('video_summary_service.highlight_api.export', return_value=Artifact(b'<html>private</html>', 'text/html; charset=utf-8', 'RECALL.html')) as export:
                        thread = threading.Thread(target=server.handle_request)
                        thread.start()
                        request = LocalConnection(path)
                        try:
                            headers = {'Authorization':'Bearer test-only'} if authorized else {}
                            request.request('GET', '/v1/highlights?videos=01234567-89ab-4def-8000-0123456789ab&format=html', headers=headers)
                            response = request.getresponse()
                            self.assertEqual(response.status, 200 if authorized else 401)
                            self.assertEqual(response.getheader('Cache-Control'), 'no-store')
                            if authorized:
                                self.assertEqual(response.getheader('X-Content-Type-Options'), 'nosniff')
                                self.assertIn('attachment', response.getheader('Content-Disposition'))
                                self.assertEqual(response.read(), b'<html>private</html>')
                                export.assert_called_once()
                            else:
                                response.read()
                                export.assert_not_called()
                        finally:
                            request.close()
                            thread.join(3)

    def test_unix_transport_and_unknown_video(self) -> None:
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            path = str(Path(root) / "test.sock")
            with api.LocalServer(path, api.Handler) as server:
                with patch.object(api, "query_video", return_value=[]) as query:
                    thread = threading.Thread(target=server.handle_request)
                    thread.start()
                    request = LocalConnection(path)
                    try:
                        request.request("GET", "/v1/videos?video=some%20video.MP4")
                        response = request.getresponse()
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        self.assertEqual(json.load(response), {"api_version": 1, "results": []})
                    finally:
                        request.close()
                        thread.join(3)
                    query.assert_called_once_with("some video.MP4")

    def test_asset_link_and_invalid_query(self) -> None:
        asset = "01234567-89ab-4def-8000-0123456789ab"
        url = "https://immich.app.home.panderosystems.com/photos/" + asset
        with patch.object(api, "query_video", return_value=[{"asset": asset}]) as query:
            status, result = api.dispatch("/v1/videos?" + urlencode({"video": url}))
            self.assertEqual(status, HTTPStatus.OK)
            self.assertEqual(result["results"], [{"asset": asset}])
            query.assert_called_once_with(asset)
        for target in ("/v1/videos", "/v1/videos?video=a&video=b",
                       "/v1/videos?video=https%3A%2F%2Fexample.com%2Fphotos%2Fa",
                       "/v1/videos?video=%00a", "/v1/catalog?job=arbitrary"):
            with self.subTest(target=target):
                self.assertEqual(api.dispatch(target)[0], HTTPStatus.BAD_REQUEST)
