"""Completion is explicit processing evidence, never inferred from named faces."""
import unittest
from video_summary_service.face_status import processing_status,for_video


class FaceStatusTests(unittest.TestCase):
    def test_detected_unmatched_faces_require_recognition_receipt(self):
        frames=[{'sample':'a'},{'sample':'b'}]
        receipts=[{'sample_id':'a','evidence':{'native':{'state':'detected','faces':[{'person_id':'named'}]}}},
                  {'sample_id':'b','evidence':{'native':{'state':'detected','faces':[{'person_id':None}]}}}]
        result=processing_status(frames,receipts)
        self.assertEqual((result['status'],result['completed_frames'],result['remaining_frames']),('incomplete',1,1))
        receipts[1]['evidence']['recognition']={'complete':True}
        result=processing_status(frames,receipts)
        self.assertEqual(result['status'],'complete');self.assertTrue(result['complete'])

    def test_empty_detected_frame_is_complete_but_no_retained_frames_is_unknown(self):
        result=processing_status([{'sample':'a'}],[{'sample_id':'a','evidence':{'native':{'state':'detected','faces':[]}}}])
        self.assertEqual(result['status'],'complete')
        result=processing_status([],[]);self.assertEqual(result['status'],'unknown');self.assertIsNone(result['complete'])

    def test_missing_receipts_are_incomplete_and_duplicate_receipts_do_not_inflate_counts(self):
        receipt={'sample_id':'a','evidence':{'native':{'state':'detected','faces':[]}}}
        result=processing_status([{'sample':'a'},{'sample':'b'}],[receipt,receipt])
        self.assertEqual(result['completed_frames'],1);self.assertFalse(result['complete'])

    def test_other_source_receipts_and_named_boxes_cannot_claim_completion(self):
        item={'asset':'video','source_version':'version','source_sha256':'sha','binding_digest':'binding',
              'native_frames':[{'sample':'a','metadata':{'source_sha256':'sha'}}],
              'people':{'named_people':[{'name':'Named person'}]},
              'linked_keyframes':[{'sample_id':'a','source_record':{'asset':'video','source_version':'version','sample_id':'a',
                  'evidence':{'source_sha256':'sha','binding_digest':'binding','native':{'state':'detected','faces':[]}}}}]}
        self.assertTrue(for_video(item)['complete'])
        item['linked_keyframes'][0]['source_record']['evidence']['source_sha256']='old'
        self.assertEqual(for_video(item)['status'],'incomplete')
        item['native_frames'][0]['metadata']['source_sha256']='old'
        self.assertEqual(for_video(item)['status'],'unknown')
