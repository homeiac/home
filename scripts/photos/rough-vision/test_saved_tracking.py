"""Reject altered evidence and ensure chunks retain original sample timing."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image
from render_saved_tracking import render_frame, scopes, validate, write_gif, transcript_segments, transcript_html, face_identity_labels, location_evidence, location_html


class SavedTrackingTests(unittest.TestCase):
    def setUp(self):
        self.sample={'id':'sample','pts':0,'origin_pts':0,'time_base':'1/1000','time':0.0,
                     'source_sha256':'a'*64,'sha256':'b'*64,'geometry':{'output':[100,100]}}
        self.observation={**self.sample,'sample_id':'sample','frame_sha256':'b'*64,'box':[10,10,90,90],'track':'track'}
        self.data={'source_sha256':'a'*64,'samples':[self.sample],'observations':[self.observation],'faces':[]}

    def test_rejects_mismatched_pixels_clock_and_source(self):
        validate(self.data)
        for key,value in [('frame_sha256','c'*64),('source_sha256','d'*64),('time',1.0),('pts',1),('geometry',{'output':[99,100]})]:
            altered=copy.deepcopy(self.data);altered['observations'][0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):validate(altered)

    def test_latest_scope_revision_and_order(self):
        def row(kind,identity,start,description):
            return {'kind':kind,'result':{'scope':{'id':identity,'start':start,'description':description}}}
        rows=[row('chunk','b',3,'new'),row('video','video',0,'whole'),row('chunk','a',0,'first'),row('chunk','b',3,'old')]
        result=scopes({'results':rows})
        self.assertEqual([r['result']['scope']['id'] for r in result],['video','a','b'])
        self.assertEqual(result[-1]['result']['scope']['description'],'new')

    def test_render_checks_frame_hash_and_hides_low_score_joints(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'frame.png';Image.new('RGB',(100,100),'black').save(path)
            sample={**self.sample,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
            obs={**self.observation,'xy':[[50,50]]*17,'scores':[0.1]*17}
            low=render_frame(sample,[obs],[],path,{'track':('T1','#ffcd55')},100)
            obs['scores']=[0.9]*17
            high=render_frame(sample,[obs],[],path,{'track':('T1','#ffcd55')},100)
            self.assertEqual(low.getpixel((50,122)),(0,0,0))
            self.assertNotEqual(high.getpixel((50,122)),(0,0,0))
            with self.assertRaises(ValueError):render_frame(self.sample,[],[],path,{},100)

    def test_gif_retains_sample_interval(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'tracking.gif'
            write_gif(path,[Image.new('RGB',(10,10),'red'),Image.new('RGB',(10,10),'blue')],[3.2,3.47])
            with Image.open(path) as image:
                self.assertEqual(image.n_frames,2)
                self.assertEqual(image.info['duration'],270)

    def test_transcript_overlap_preserves_text_and_boundaries(self):
        rows=[{'start':0,'end':2,'text':'before'}, {'start':2,'end':4,'text':'<script>keep raw</script>'},
              {'start':4,'end':6,'text':'crosses end'}, {'start':5,'end':7,'text':'after'}]
        result={'scope':{'start':2,'end':5},'shared':{'context':{'saved_audio':[{'id':'job','transcript':json.dumps(rows)}]}}}
        chosen=transcript_segments(result)
        self.assertEqual([(r['start'],r['end']) for r in chosen],[(2,4),(4,6)])
        self.assertEqual(chosen[0]['text'],'<script>keep raw</script>')
        self.assertIsNone(chosen[0]['speaker_track'])
        markup=transcript_html(chosen)
        self.assertNotIn('<script>',markup)
        self.assertIn('&lt;script&gt;',markup)

    def test_missing_transcript_is_explicit(self):
        self.assertEqual(transcript_segments({'scope':{'start':0,'end':1}}),[])
        self.assertIn('No saved transcript',transcript_html([]))

    def test_native_person_group_survives_frame_and_body_track_changes(self):
        faces=[{'face_id':str(i),'frame_asset':str(i),'time':i//2,'box':[i%2*20,0,i%2*20+10,10],'geometry':{'output':[100,100]}} for i in range(6)]
        live=[{'face_id':f['face_id'],'frame_asset':f['frame_asset'],'box':f['box'],'image_extent':[100,100],
               'person_id':'person-'+str(int(f['face_id'])%2)} for f in faces]
        data={'asset':'asset','faces':faces};snapshot={'asset':'asset','observed':1,'links':live}
        labels=face_identity_labels(data,snapshot)
        self.assertEqual([labels[str(i)]['number'] for i in range(6)],[1,2,1,2,1,2])
        snapshot['links'][0]['box']=[0,0,11,10]
        with self.assertRaises(ValueError):face_identity_labels(data,snapshot)

    def test_missing_person_link_never_invents_identity(self):
        self.assertEqual(face_identity_labels({'asset':'a','faces':[]},None),{})

    def test_recorded_gps_and_enrichment_remain_separate(self):
        snapshot={'asset_metadata':{'asset':'a','city':'Town','state':'Town','country':'Country',
                   'latitude':12.3,'longitude':45.6,'source':'live_immich_asset_metadata'}}
        context={'asset':'a','binding':'path_size_hint','gps_enrichment':[{'status':'done','summary':'Possible <landmark>'}]}
        value=location_evidence('a',snapshot,context)
        self.assertEqual(value['place'],'Town, Country')
        self.assertEqual(value['coordinates'],{'latitude':12.3,'longitude':45.6})
        markup=location_html(value)
        self.assertIn('model output',markup)
        self.assertIn('Possible &lt;landmark&gt;',markup)
        with self.assertRaises(ValueError):location_evidence('b',snapshot,context)

    def test_location_absence_is_not_inferred(self):
        value=location_evidence('a',None,None)
        self.assertIsNone(value['place']);self.assertIsNone(value['coordinates'])
        self.assertIn('No completed saved GPS-context enrichment',location_html(value))


if __name__=='__main__':unittest.main()
