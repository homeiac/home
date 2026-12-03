"""Run on the existing worker interpreter; no household media or model inference."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import numpy as np

def load(path):
    spec=importlib.util.spec_from_file_location('geometry_'+str(hash(path)),path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.geometry

class GeometryTests(unittest.TestCase):
    def test_actual_mpeg_ratio_and_round_trip(self):
        stream={'width':720,'height':480,'sample_aspect_ratio':'8:9'}
        transform,w,h,proof=new(stream,960)
        self.assertEqual((640,480),(w,h));self.assertEqual('8:9',proof['source_sample_aspect_ratio'])
        forward=np.array(proof['source_to_output']);inverse=np.array(proof['output_to_source'])
        np.testing.assert_allclose(forward@[720,480,1],[640,480,1])
        np.testing.assert_allclose(inverse@forward,np.eye(3))

    def test_rotations_and_wide_pixels(self):
        for rotation in (0,90,-90,270,180,-180):
            stream={'width':720,'height':480,'sample_aspect_ratio':'32:27','side_data_list':[{'rotation':rotation}]}
            _,w,h,proof=new(stream,960)
            expected=(480,854) if rotation in (90,-90,270) else (854,480)
            self.assertEqual(expected,(w,h))
            matrix=np.array(proof['source_to_output'])
            corners=np.array([[0,0,1],[720,0,1],[0,480,1],[720,480,1]]).T
            actual=(matrix@corners)[:2]
            np.testing.assert_allclose(actual.min(axis=1),[0,0],atol=1e-10)
            np.testing.assert_allclose(actual.max(axis=1),[w,h])
            np.testing.assert_allclose(np.array(proof['output_to_source'])@matrix,np.eye(3),atol=1e-10)

    def test_square_pixel_compatibility(self):
        for width,height in ((720,480),(1920,1080),(4032,3024),(641,479)):
            for r in (0,90,-90,180,270):
                stream={'width':width,'height':height,'sample_aspect_ratio':'1:1','side_data_list':[{'rotation':r}]}
                self.assertEqual(old(stream,960),new(stream,960))

    def test_unknown_and_reflected_remain_rejected(self):
        for ratio in ('-1:2','1:0',''):
            with self.assertRaises(ValueError):new({'width':720,'height':480,'sample_aspect_ratio':ratio},960)
        stream={'width':720,'height':480,'sample_aspect_ratio':'8:9','side_data_list':[{'side_data_type':'Display Matrix','displaymatrix':'0: 1 2 3'}]}
        with self.assertRaisesRegex(ValueError,'reflection_shear'):new(stream,960)

    def test_mjpeg_without_ratio_keeps_encoded_grid_explicit(self):
        stream={'codec_name':'mjpeg','width':640,'height':480}
        _,w,h,proof=new(stream,960)
        self.assertEqual((640,480),(w,h))
        self.assertIsNone(proof['source_sample_aspect_ratio'])
        self.assertEqual('encoded_pixel_grid_unspecified_mjpeg',proof['aspect_ratio_basis'])
        for ratio in (None,'N/A','0:1'):
            _,w,h,proof=new({**stream,'codec_name':'h264','sample_aspect_ratio':ratio},960)
            self.assertEqual((w,h),(640,480))
            self.assertEqual(proof['aspect_ratio_basis'],'encoded_pixel_grid_unspecified_sar')
            self.assertEqual(proof['source_sample_aspect_ratio'],ratio)
        phone={'width':1440,'height':1080,'codec_name':'hevc','pix_fmt':'yuv420p','side_data_list':[
            {'side_data_type':'Frame Cropping','crop_top':50,'crop_bottom':50,'crop_left':66,'crop_right':66},
            {'side_data_type':'Display Matrix','rotation':-90,'displaymatrix':'0: 0 65536 0\n1: -65536 0 0\n2: 70778880 0 1073741824'}]}
        _,w,h,proof=new(phone,960)
        self.assertEqual((w,h),(720,960))
        corners=np.array([[66,50,1],[1374,50,1],[66,1030,1],[1374,1030,1]]).T
        matrix=np.array(proof['source_to_output']);actual=(matrix@corners)[:2]
        np.testing.assert_allclose(actual.min(axis=1),[0,0],atol=1e-10)
        np.testing.assert_allclose(actual.max(axis=1),[w,h])
        np.testing.assert_allclose(np.array(proof['output_to_source'])@matrix,np.eye(3),atol=1e-10)

    def test_generated_native_decode_dimensions(self):
        with tempfile.TemporaryDirectory(prefix='geometry-qualification-') as folder:
            source=Path(folder)/'fixture.mpg'
            subprocess.run([ffmpeg,'-v','error','-f','lavfi','-i','testsrc2=size=720x480:rate=30','-t','0.2','-vf','setsar=8/9','-c:v','mpeg2video','-threads','1',str(source)],check=True)
            stream=json.loads(subprocess.check_output([ffprobe,'-v','error','-select_streams','v:0','-show_streams','-of','json',str(source)]))['streams'][0]
            transform,w,h,_=new(stream,960)
            frame=subprocess.check_output([ffmpeg,'-v','error','-noautorotate','-i',str(source),'-frames:v','1','-vf',transform+f'scale={w}:{h}','-threads','1','-f','rawvideo','-pix_fmt','bgr24','pipe:1'])
            self.assertEqual((640,480,len(frame)),(w,h,w*h*3))

if __name__=='__main__':
    old,new=map(load,sys.argv[1:3]);ffmpeg,ffprobe=sys.argv[3:5]
    result=unittest.main(argv=[sys.argv[0]],exit=False).result
    print(json.dumps({'tests_run':result.testsRun,'successful':result.wasSuccessful()}))
    sys.exit(0 if result.wasSuccessful() else 1)
