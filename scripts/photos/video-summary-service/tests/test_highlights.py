"""Exercise actual artifacts and the source/identity boundaries, without private fixtures."""
import copy
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from video_summary_service import highlights as h, highlight_api

ASSET = '01234567-89ab-4def-8000-0123456789ab'


def fixture():
    stream = BytesIO()
    Image.new('RGB', (64, 96), '#345678').save(stream, 'JPEG')
    raw = stream.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    item = {'asset':ASSET,'source_sha256':'a'*64,'binding_digest':'b'*64,'run':'general-fixture',
            'summary_receipt_sha256':'c'*64,'source_version':json.dumps(['/external/gphotos/test.mp4',0,0]),
            'completed_publications':[{'profile':'general-daft-library-v1'}],
            'saved_result':{'child_revisions':[{'status':'complete'}]},
            'saved_preparation':{'status':'verified','panels':[{'sample':{'id':'s0'},'observations':[]}],
                                 'tracking':{'method':'single_frame_only'}},
            'native_frames':[{'sample':'s0','frame_path':'/var/lib/household-video/example.jpg','frame_digest':digest,
                              'metadata':{'id':'s0','time':0,'source_sha256':'a'*64,'sha256':digest,'geometry':{'output':[64,96]}}}],
            'native_observations':[],'people':{'named_people':[{'name':'Example','person_id':'person-fixture',
                'evidence':[{'binding':'source_current_immich_keyframe','sample_id':'s0','image_size':[64,96],
                             'box':[10,10,30,30],'face_id':'face-fixture'}]}]},
            'recorded_location':{'place':{'city':'Example city'}},'clips':[],
            'immich_saved_context':{'records':[{'asset':ASSET,'capture_metadata':{'dateTimeOriginal':'2025-01-01T00:00:00Z','timeZone':'UTC'}}]},
            'consolidated_summary':{'narrative':'Saved description'}}
    return item, raw


class EvidenceTests(unittest.TestCase):
    def test_named_action_narrative_reaches_whole_video_and_chunk_export(self):
        item,_=fixture()
        named={'value':'Example: Standing beside the trophy holder.',
               'actor_actions':[{'name':'Example','value':'Example: Standing beside the trophy holder.'}]}
        item['identity_resolved']={'narrative':named}
        item['consolidated_summary']['narrative']=named['value']
        item['clips']=[{'scope':{'start':0,'end':1,'description':{'value':'A person stands.'}},
                        'identity_resolved':{'narrative':named}}]
        clip=h.normalize(item,'scene-1',{}, {})
        self.assertEqual(clip['narrative'],named['value'])
        self.assertEqual(clip['chunks'][0]['description'],named['value'])
        self.assertEqual(clip['named_actions'],named['actor_actions'])

    def authoritative_faces(self):
        item, raw = fixture()
        face = item['people']['named_people'][0]['evidence'][0]
        link = {'asset': 'frame-asset', 'sample_id': 's0'}
        item['linked_keyframes'] = [link]
        item['immich_saved_context'] = {'status': 'available', 'requested_assets': 2, 'returned_assets': 2,
            'records': [{'asset': ASSET, 'sample': None, 'faces': []},
                        {'asset': 'frame-asset', 'sample': link, 'faces': [
                            {**face, 'name': 'Example', 'person_id': 'person-fixture'}]}]}
        return item, raw

    def test_face_boxes_and_names_survive_missing_people_projection(self):
        item, _ = self.authoritative_faces()
        item['people']['named_people'] = []
        result = h.normalize(item, 'scene-1', {}, {})
        self.assertEqual(result['people'], ['Example'])
        self.assertEqual(result['frames'][0]['faces'], [{
            'name': 'Example', 'saved_name': 'Example', 'person_id': 'person-fixture',
            'box': [10,10,30,30], 'face_id': 'face-fixture'}])

    def test_incomplete_or_unavailable_face_reads_cannot_silently_export(self):
        for state in ('read_unavailable', 'missing_frame'):
            item, _ = self.authoritative_faces()
            if state == 'read_unavailable':
                item['immich_saved_context']['status'] = state
            else:
                item['immich_saved_context']['records'].pop()
            with self.subTest(state=state), self.assertRaises(h.HighlightError):
                h.normalize(item, 'scene-1', {}, {})

    def test_authoritative_face_geometry_or_binding_mismatch_is_explicit(self):
        for change in ('geometry', 'binding'):
            item, _ = self.authoritative_faces()
            record = item['immich_saved_context']['records'][1]
            if change == 'geometry': record['faces'][0]['image_size'] = [96,64]
            else: record['sample'] = {'asset':'frame-asset', 'sample_id':'wrong'}
            with self.subTest(change=change), self.assertRaises(h.HighlightError):
                h.normalize(item, 'scene-1', {}, {})

    def test_verified_empty_face_records_are_allowed(self):
        item, _ = self.authoritative_faces()
        item['immich_saved_context']['records'][1]['faces'] = []
        result = h.normalize(item, 'scene-1', {}, {})
        self.assertEqual(result['frames'][0]['faces'], [])
        self.assertEqual(result['people'], [])

    def test_edge_crossing_native_face_is_clipped_and_keeps_its_identity(self):
        item,_=self.authoritative_faces()
        face=item['immich_saved_context']['records'][1]['faces'][0]
        extent=face['image_size'];face['box']=[-5,-12,extent[0]+4,30]
        original=copy.deepcopy(face)
        people=h.overlay_people(item)
        self.assertEqual(people[0]['evidence'][0]['box'],[0,0,extent[0],30])
        self.assertEqual(people[0]['evidence'][0]['native_box'],original['box'])
        clip=h.normalize(item,'scene',{}, {})
        self.assertEqual(clip['frames'][0]['faces'][0]['name'],'Example')
        self.assertEqual(face,original)

    def test_off_image_nonfinite_reversed_and_wrong_size_faces_are_rejected(self):
        for box in ([80,80,90,90],[30,10,10,30],[0,float('nan'),30,30],[0,0,float('inf'),30]):
            item,_=self.authoritative_faces()
            item['immich_saved_context']['records'][1]['faces'][0]['box']=box
            with self.subTest(box=box),self.assertRaises(h.HighlightError):h.normalize(item,'scene',{}, {})

    def test_highlight_uses_saved_likely_rubbing_and_keeps_visual_claim(self):
        item,_=fixture()
        visual={'value':'Touching the statue','usable_confidence':.8}
        event={'rubbing_label':'likely_rubbing','statue_rubbing_candidate':True,
               'summary':"Likely rubbing the statue's belly.",
               'motion_check':{'evidence':[{'frame_index':0},{'frame_index':1}]}}
        item['saved_result']['scope']={'activity':visual,'hand_interactions':[event]}
        result=h.normalize(item,'scene-1',{}, {})
        self.assertEqual(result['activity']['value'],event['summary'])
        self.assertEqual(result['activity']['evidence_frames'],[0,1])
        self.assertIsNone(result['activity']['usable_confidence'])
        self.assertEqual(result['visual_activity']['value'],visual['value'])
        self.assertEqual(result['hand_interactions'],[event])

    def test_reject_mismatched_observation_source(self):
        for key,value in [('sample_id','other'),('source_sha256','old'),('time',2),('geometry',{})]:
            item,_=fixture()
            item['saved_preparation']['panels'][0]['observations']=[{'track':'T1',key:value}]
            with self.subTest(key=key),self.assertRaisesRegex(h.HighlightError,'observation_source_mismatch'):
                h.normalize(item,'scene-1',{}, {})
    def test_saved_action_and_user_context_remain_distinct(self):
        item,_=fixture()
        claim={'value':'Moves a hand back and forth','usable_confidence':.8,'evidence_frames':[0,1], 'uncertainty':'Contact not resolved'}
        context={'asset':ASSET,'source_sha256':'a'*64,'provenance':'user_provided','statement':'For good luck'}
        item['saved_result'].update(scope={'activity':claim},shared={'context':{'user_context':context}})
        result=h.normalize(item,'scene-1',{}, {})
        self.assertEqual(result['activity']['value'],claim['value'])
        self.assertEqual(result['user_context'],context)
        claim['binding_errors']=['outside_scope']
        self.assertIsNone(h.normalize(item,'scene-1',{}, {})['activity'])
        context['source_sha256']='changed'
        with self.assertRaises(h.HighlightError):h.normalize(item,'scene-1',{}, {})
    def test_exact_face_geometry_and_binding_only(self):
        item,_ = fixture()
        original = item['people']['named_people'][0]['evidence'][0]
        item['people']['named_people'][0]['evidence'] += [
            {**original,'sample_id':'other'}, {**original,'image_size':[96,64]},
            {**original,'binding':'original_immich_asset'}]
        result=h.normalize(item,'scene-1',{}, {'Example':'You'})
        self.assertEqual(len(result['frames'][0]['faces']),1)
        self.assertEqual(result['frames'][0]['faces'][0]['saved_name'],'Example')
        self.assertEqual(result['frames'][0]['faces'][0]['name'],'You')
        self.assertEqual(result['frames'][0]['observations'],[])

    def test_reject_incomplete_and_source_changed(self):
        for field in ('child','source','preparation'):
            item,_=fixture()
            if field=='child':item['saved_result']['child_revisions'][0]['status']='failed'
            elif field=='source':item['native_frames'][0]['metadata']['source_sha256']='changed'
            else:item['saved_preparation']['status']='binding_mismatch'
            with self.subTest(field=field),self.assertRaises(h.HighlightError):h.normalize(item,'scene-1',{}, {})

    def test_reject_media_mismatch(self):
        item,raw=fixture()
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(h.HighlightError):
                h.prepare({'clips':[{'asset':ASSET}],'originals':False},Path(folder),lambda _: [item],lambda _: b'wrong')

    def test_extent_is_checked_even_with_matching_digest(self):
        item,raw=fixture();item['native_frames'][0]['metadata']['geometry']['output']=[96,64]
        with tempfile.TemporaryDirectory() as folder,self.assertRaises(h.HighlightError):
            h.prepare({'clips':[{'asset':ASSET}],'originals':False},Path(folder),lambda _: [item],lambda _:raw)

    def test_path_and_selection_boundaries(self):
        for values in ([],[ASSET,ASSET],['../../etc/passwd'],[ASSET]*7):
            with self.subTest(values=values),self.assertRaises(h.HighlightError):h.identifiers(values)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'outside.jpg';path.write_bytes(b'private')
            with self.assertRaises(h.HighlightError):h.read_local_media({'path':str(path),'kind':'frame','sha256':hashlib.sha256(b'private').hexdigest()})

    def test_stored_text_cannot_break_out_of_script(self):
        item,raw=fixture();item['consolidated_summary']['narrative']='</script><script>alert(1)</script>'
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            outputs=h.render({'clips':[{'asset':ASSET}],'originals':False},root,lambda _: [item],lambda _:raw,'html')
            page=Path(outputs['html']).read_text()
            self.assertNotIn('</script><script>alert',page)
            self.assertIn('\\u003c/script>',page)
            self.assertNotIn('<script src=',page)
            self.assertNotIn('href="highlight.mp4"',page)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required for artifact check')
    def test_real_html_and_mp4_artifacts(self):
        item,raw=fixture()
        with tempfile.TemporaryDirectory() as folder:
            result=h.render({'clips':[{'asset':ASSET}],'originals':False},Path(folder),lambda _: [item],lambda _:raw,'both')
            probe=json.loads(subprocess.check_output(['ffprobe','-v','quiet','-show_entries','format=duration:stream=codec_name,width,height','-of','json',result['mp4']]))
            self.assertEqual(float(probe['format']['duration']),8)
            self.assertEqual((probe['streams'][0]['width'],probe['streams'][0]['height']),(1280,720))
            receipt=json.loads(Path(result['receipt']).read_text())
            self.assertEqual(receipt['outputs']['mp4']['sha256'],hashlib.sha256(Path(result['mp4']).read_bytes()).hexdigest())
            self.assertIn('data:video/mp4;base64,',Path(result['html']).read_text())


class EndpointTests(unittest.TestCase):
    def test_request_contract(self):
        self.assertEqual(highlight_api.parse_request('/v1/highlights?videos='+ASSET+'&format=html'),([ASSET],'html'))
        for query in ('format=html','videos='+ASSET+'&format=html&format=mp4',
                      'videos='+ASSET+'&format=both','videos='+ASSET+'&format=mp4',
                      'videos='+ASSET+'&format=exe','videos=../../etc/passwd&format=html'):
            with self.subTest(query=query),self.assertRaises(ValueError):highlight_api.parse_request('/v1/highlights?'+query)

    def test_disabled_and_busy_never_read_data(self):
        target='/v1/highlights?videos='+ASSET+'&format=html'
        with patch.dict(os.environ,{'VIDEO_SUMMARY_ENABLE_HIGHLIGHTS':'0'}),patch('video_summary_service.highlight_api.render') as render:
            with self.assertRaises(RuntimeError):highlight_api.export(target,None)
            render.assert_not_called()
        with patch.dict(os.environ,{'VIDEO_SUMMARY_ENABLE_HIGHLIGHTS':'1'}):
            highlight_api.RENDER_SLOT.acquire()
            try:
                with self.assertRaises(highlight_api.BusyError):highlight_api.export(target,None)
            finally:highlight_api.RENDER_SLOT.release()

    def test_failure_releases_slot_and_temporary_files(self):
        roots=[]
        def fail(spec,root,*args):roots.append(root);raise h.HighlightError('failed')
        with patch.dict(os.environ,{'VIDEO_SUMMARY_ENABLE_HIGHLIGHTS':'1'}),patch('video_summary_service.highlight_api.render',side_effect=fail):
            with self.assertRaises(h.HighlightError):highlight_api.export('/v1/highlights?videos='+ASSET+'&format=html',None)
        self.assertTrue(all(not root.exists() for root in roots))
        self.assertTrue(highlight_api.RENDER_SLOT.acquire(blocking=False));highlight_api.RENDER_SLOT.release()
