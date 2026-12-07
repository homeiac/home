"""Legacy receipts restore exact geometry without accepting nearby/wrong frames."""
import copy
import unittest
from video_summary_service import frame_metadata as f,face_status,publications


def fixture():
    sample={'id':'sample','sha256':'frame-sha','source_sha256':'source-sha',
            'geometry':{'output':[960,540]},'time':0.,'pts':0,'time_base':'1/24000','origin_pts':0}
    frame={'asset':'asset','sample':'sample','frame_digest':'frame-sha','pts':0,
           'time_base':'1/24000','origin_pts':0,'metadata':{'source':'verified_sqlite_snapshot'}}
    receipt={'asset':'asset','source_version':'version','sample_id':'sample','receipt_sha256':'receipt-sha',
             'evidence':{'source_sha256':'source-sha','binding_digest':'binding','sample':sample,
                         'native':{'state':'detected','faces':[]},'recognition':{'complete':True}}}
    return {'asset':'asset','source_version':'version','source_sha256':'source-sha','binding_digest':'binding',
            'native_frames':[frame],'linked_keyframes':[{'sample_id':'sample','source_record':receipt}]}


class FrameMetadataTests(unittest.TestCase):
    def test_saved_geometry_and_backfill_completion_recovered_without_mutating_input(self):
        item=fixture();before=copy.deepcopy(item);frames=f.recover(item)
        self.assertEqual(item,before)
        self.assertEqual(frames[0]['metadata']['geometry'],{'output':[960,540]})
        self.assertEqual(frames[0]['metadata_recovery']['receipt_sha256'],'receipt-sha')
        self.assertTrue(face_status.for_video({**item,'native_frames':frames})['complete'])
        self.assertNotEqual(publications.input_digest(item),publications.input_digest({**item,'native_frames':frames}))

    def test_modern_frames_and_publication_keys_are_unchanged(self):
        item=fixture();sample=item['linked_keyframes'][0]['source_record']['evidence']['sample']
        item['native_frames'][0]['metadata'].update({key:sample[key] for key in f.FIELDS})
        self.assertEqual(f.recover(item),item['native_frames'])
        self.assertEqual(publications.key(item),publications.key({**item,'native_frames':f.recover(item)}))

    def test_other_source_frame_timestamp_binding_and_duplicate_receipts_are_not_used(self):
        for mode in ('source','version','asset','binding','digest','pts','sample','duplicate','missing'):
            item=fixture();receipt=item['linked_keyframes'][0]['source_record']
            sample=receipt['evidence']['sample']
            if mode=='source':receipt['evidence']['source_sha256']='old'
            if mode=='version':receipt['source_version']='old'
            if mode=='asset':receipt['asset']='other'
            if mode=='binding':receipt['evidence']['binding_digest']='old'
            if mode=='digest':sample['sha256']='other'
            if mode=='pts':sample['pts']=1
            if mode=='sample':sample['id']='other'
            if mode=='duplicate':item['linked_keyframes']*=2
            if mode=='missing':sample.pop('geometry')
            with self.subTest(mode=mode):self.assertEqual(f.recover(item),item['native_frames'])

    def test_conflicting_native_metadata_is_never_overwritten(self):
        for field,value in [('source_sha256','old'),('geometry',{'output':[480,270]}),('time',1.)]:
            item=fixture();item['native_frames'][0]['metadata'][field]=value
            with self.subTest(field=field):self.assertEqual(f.recover(item),item['native_frames'])

    def test_recovery_is_idempotent_and_authority_comparison_uses_its_own_receipts(self):
        item=fixture();frames=f.recover(item)
        self.assertEqual(f.recover({**item,'native_frames':frames}),frames)
        self.assertEqual(f.recover(item,item['native_frames'],[]),item['native_frames'])

    def test_existing_composer_binds_names_and_actions_after_metadata_recovery(self):
        from test_identity_narrative import group_fixture
        from video_summary_service.identity_narrative import resolve_scope
        item,scope=group_fixture(3)
        item.update(asset='asset',source_version='version',binding_digest='binding',linked_keyframes=[])
        for index,frame in enumerate(item['native_frames']):
            sample={**frame['metadata'],'time':float(index),'pts':index,'time_base':'1/1','origin_pts':0}
            frame.update(asset='asset',pts=index,time_base='1/1',origin_pts=0,metadata={'source':'verified_sqlite_snapshot'})
            receipt={'asset':'asset','source_version':'version','sample_id':frame['sample'],'receipt_sha256':str(index),
                'evidence':{'source_sha256':'source','binding_digest':'binding','sample':sample}}
            item['linked_keyframes'].append({'sample_id':frame['sample'],'source_record':receipt})
        self.assertNotIn('Name00',resolve_scope(item,scope)['narrative']['value'])
        item['native_frames']=f.recover(item)
        result=resolve_scope(item,scope)['narrative']
        for name in ('Name00','Name01','Name02'):
            self.assertIn(name,result['value'])
            self.assertTrue(any(action['name']==name for action in result['actor_actions']))
