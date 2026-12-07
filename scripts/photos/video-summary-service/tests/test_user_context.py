"""Keep user knowledge source-bound and distinct from model observations."""
import unittest
from video_summary_service.reader import supplied_context, consolidate


class ContextTests(unittest.TestCase):
    def test_statue_contact_is_available_without_rubbing_confirmation(self):
        event={'statue_contact_candidate':True,'statue_rubbing_candidate':False,
               'object_kind':'statue','statue_body_part':'belly',
               'motion_check':{'status':'inconclusive'}}
        item={'asset':'a','source_sha256':'s','saved_result':{'scope':{'hand_interactions':[event]}},
              'summary':'Hand against statue.', 'people':{'named_people':[]},
              'saved_preparation':{'status':'verified'}, 'native_face_links':[],
              'activity_candidates':[], 'native_action_results':[], 'current_specialist_enrichment':[],
              'recorded_location':None,'location_status':'unknown','native_frames':[],'native_observations':[]}
        consolidate([item])
        review=item['consolidated_summary']['statue_interactions']
        self.assertEqual(review['contact_candidates'],[event])
        self.assertEqual(review['rubbing_events'],[])
        self.assertEqual(review['contact_candidates'][0]['motion_check']['status'],'inconclusive')
        event.update({'rubbing_label':'likely_rubbing','statue_rubbing_candidate':True,
                      'summary':"Likely rubbing the statue's belly: visible hand contact and measured movement within the statue bounds."})
        event['motion_check']['status']='supported'
        consolidate([item]);consolidate([item])
        self.assertEqual(item['summary'].count('Likely rubbing'),1)
        self.assertIn(event['summary'],item['consolidated_summary']['narrative'])
        self.assertEqual(item['consolidated_summary']['statue_interactions']['rubbing_events'],[event])

    def test_narrative_preserves_observation_and_attributes_context_once(self):
        context={'asset':'a','source_sha256':'s','provenance':'user_provided',
                 'statement':'Rubbing for good luck. Additional review context.'}
        item={'asset':'a','source_sha256':'s','saved_result':{'shared':{'context':{'user_context':context}}},
              'summary':'Hand against statue.', 'people':{'named_people':[]},
              'saved_preparation':{'status':'verified'}, 'native_face_links':[],
              'activity_candidates':[], 'native_action_results':[], 'current_specialist_enrichment':[],
              'recorded_location':None,'location_status':'unknown','native_frames':[],'native_observations':[]}
        consolidate([item]);consolidate([item])
        self.assertEqual(item['summary'],'Hand against statue. User-provided context: Rubbing for good luck.')
        self.assertEqual(item['consolidated_summary']['user_context'],context)
        item['transcript_segments']=[]
        item['saved_result']['shared']['context']['saved_audio']=[{'audio_state':'uncertain_speech'}]
        consolidate([item])
        self.assertEqual(item['consolidated_summary']['audio']['status'],'uncertain_speech')
        item['saved_result']['shared']['context']['saved_audio']=[{'audio_state':'no_speech'}]
        consolidate([item])
        self.assertEqual(item['consolidated_summary']['audio']['status'],'no_speech_detected')
        item['transcript_segments']=[{'start':0,'end':1,'text':'Example'}]
        consolidate([item])
        self.assertEqual(item['consolidated_summary']['audio']['status'],'transcribed')

    def test_exact_source_required(self):
        context={'asset':'a','source_sha256':'s','provenance':'user_provided','statement':'For good luck'}
        item={'asset':'a','source_sha256':'s','saved_result':{'shared':{'context':{'user_context':context}}}}
        self.assertEqual(supplied_context(item),context)
        for field,value in [('asset','b'),('source_sha256','old'),('provenance','model'),('statement','')]:
            with self.subTest(field=field):
                changed={**context,field:value}
                item['saved_result']['shared']['context']['user_context']=changed
                self.assertIsNone(supplied_context(item))
