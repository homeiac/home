"""Reject altered evidence and ensure chunks retain original sample timing."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image
from render_saved_tracking import render_frame, scopes, validate, write_gif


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


if __name__=='__main__':unittest.main()
