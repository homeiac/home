"""Original-only rendering preserves saved provenance and rejects changed media."""
import hashlib
import base64
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_highlights import ASSET, fixture
from video_summary_service import video_overlay as overlay
from video_summary_service import highlight_api
from video_summary_service.highlights import HighlightError


class VideoOverlayTests(unittest.TestCase):
    def item(self):
        item, _ = fixture()
        raw = b'original video bytes for adapter test'
        digest = hashlib.sha256(raw).hexdigest()
        item['source_sha256'] = digest
        item['native_frames'][0]['metadata']['source_sha256'] = digest
        return item, raw

    def test_original_only_portable_export_and_safe_text(self):
        item, raw = self.item()
        item['consolidated_summary']['narrative'] = '</script><script>alert(1)</script>'
        requests = []
        def media(request):
            requests.append(request)
            self.assertEqual(request['kind'], 'original')
            return raw
        with tempfile.TemporaryDirectory() as folder:
            result = overlay.render({'clips':[{'asset':ASSET}]}, Path(folder), lambda _: [item], media)
            html = Path(result['html']).read_text()
            self.assertIn('data:video/mp4;base64,', html)
            self.assertNotIn('data:image', html)
            self.assertNotIn(item['consolidated_summary']['narrative'], html)
            receipt = json.loads(Path(result['receipt']).read_text())
            self.assertEqual(receipt['clips'][0]['frame_images_read'], 0)
            self.assertEqual(receipt['clips'][0]['source_sha256'], item['source_sha256'])
            self.assertEqual(len(requests), 1)
            self.assertEqual({p.name for p in Path(folder).iterdir()}, {'highlight.html','receipt.json'})

    def test_changed_original_rejected(self):
        item, _ = self.item()
        with tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(HighlightError, 'original_digest_mismatch'):
            overlay.render({'clips':[{'asset':ASSET}]}, Path(folder), lambda _: [item], lambda _: b'wrong')

    def test_mov_uses_browser_media_type_without_changing_original(self):
        item, raw = self.item()
        item['source_version'] = json.dumps(['/external/gphotos/test.MOV',0,0])
        with tempfile.TemporaryDirectory() as folder:
            result = overlay.render({'clips':[{'asset':ASSET}]}, Path(folder), lambda _: [item], lambda _: raw)
            html = Path(result['html']).read_text()
            data = json.loads(html.split('window.SHOWCASE=',1)[1].split(';</script>',1)[0])
            uri = data['clips'][0]['original']
            self.assertTrue(uri.startswith('data:video/mp4;base64,'))
            self.assertEqual(base64.b64decode(uri.split(',',1)[1]), raw)

    def test_saved_audio_segments_pass_through(self):
        item, raw = self.item()
        audio = {'status':'transcribed','segments':[{'start':1.25,'end':2.5,'text':'Saved speech only.'}]}
        item['consolidated_summary']['audio'] = audio
        with tempfile.TemporaryDirectory() as folder:
            result = overlay.render({'clips':[{'asset':ASSET}]}, Path(folder), lambda _: [item], lambda _: raw)
            html = Path(result['html']).read_text()
            embedded = html.split('window.SHOWCASE=',1)[1].split(';</script>',1)[0]
            self.assertEqual(json.loads(embedded)['clips'][0]['audio'], audio)

    def test_endpoint_renders_original_only_and_cleans_temporary_files(self):
        item, raw = self.item()
        roots, requests = [], []
        def render(*args):
            roots.append(args[1])
            return overlay.render(*args)
        def media(request):
            requests.append(request)
            self.assertEqual(request['kind'], 'original')
            return raw
        with patch.dict('os.environ', {'VIDEO_SUMMARY_ENABLE_HIGHLIGHTS':'1'}), \
                patch.object(highlight_api, 'render', side_effect=render), \
                patch.object(highlight_api, 'read_local_media', side_effect=media):
            artifact = highlight_api.export('/v1/highlights?videos='+ASSET+'&format=html', lambda _: [item])
        self.assertEqual(artifact.mime, 'text/html; charset=utf-8')
        self.assertIn(b'data:video/mp4;base64,', artifact.body)
        self.assertEqual(len(requests), 1)
        self.assertTrue(all(not root.exists() for root in roots))

    def test_missing_original_rejected(self):
        item, raw = self.item()
        item['source_version'] = json.dumps(['/elsewhere/video.mp4'])
        with tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(HighlightError, 'verified_original_video_required'):
            overlay.render({'clips':[{'asset':ASSET}]}, Path(folder), lambda _: [item], lambda _: raw)

    def test_stale_summary_rejected_before_media(self):
        item, raw = self.item()
        item['summary_publication'] = {'status':'stale'}
        with tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(HighlightError, 'current_saved_summary'):
            overlay.render({'clips':[{'asset':ASSET}]}, Path(folder), lambda _: [item], lambda _: self.fail('media read'))

    @unittest.skipUnless(shutil.which('node'), 'Node required for geometry tests')
    def test_browser_geometry(self):
        subprocess.run(['node', str(Path(__file__).with_name('test_overlay_geometry.cjs'))], check=True)


if __name__ == '__main__':
    unittest.main()
